import json
from pathlib import Path

import yaml

from boxcheck.cli import main, scan
from boxcheck.compose import check_compose
from boxcheck.dockerfile import check_dockerfile
from boxcheck.model import grade, score

FIXTURES = Path(__file__).parent / "fixtures"
KIT = Path(__file__).resolve().parents[2] / "sandbox-kit"


def rules(findings):
    return {f.rule for f in findings}


def test_bad_dockerfile_flags_expected_rules():
    findings, _, _ = scan([str(FIXTURES / "Dockerfile.bad")])
    assert {"DF001", "DF002", "DF003", "DF004", "DF005", "DF006"} <= rules(findings)


def test_dockerfile_user_is_per_stage():
    text = "FROM python:3.12 AS build\nUSER 1000\nFROM python:3.12-slim\nCOPY --from=build /a /a\n"
    assert "DF001" in rules(check_dockerfile("Dockerfile", text))


def test_dockerfile_stage_reference_and_digest_not_flagged():
    text = "FROM python:3.12@sha256:abc AS base\nFROM base\nUSER 10001\n"
    assert rules(check_dockerfile("Dockerfile", text)) == set()


def test_dockerfile_env_reference_is_not_a_secret():
    text = "FROM a:1@sha256:abc\nARG API_TOKEN\nENV API_TOKEN=$API_TOKEN\nUSER 1\n"
    assert "DF003" not in rules(check_dockerfile("Dockerfile", text))


def test_bad_compose_flags_expected_rules():
    findings, _, _ = scan([str(FIXTURES / "compose.bad.yaml")])
    assert {"CP001", "CP002", "CP003", "CP004", "CP005", "CP006", "CP007", "CP008", "CP009", "CP010",
            "CP011", "CP013"} <= rules(findings)
    assert score(findings) == 0 and grade(score(findings)) == "F"


def test_compose_default_network_is_unrestricted_egress():
    doc = yaml.safe_load("services:\n  a:\n    image: x\n")
    assert "CP012" in rules(check_compose("c.yaml", doc))


def test_compose_internal_network_and_ignore_label():
    doc = yaml.safe_load("""
services:
  a:
    image: x
    networks: [inner]
  gw:
    image: y
    networks: [inner, outer]
    labels: ["boxcheck.ignore=CP012"]
networks:
  inner: {internal: true}
  outer: {}
""")
    assert "CP012" not in rules(check_compose("c.yaml", doc))


def test_bad_pod_flags_expected_rules():
    findings, _, _ = scan([str(FIXTURES / "pod.bad.yaml")])
    assert {"K001", "K002", "K003", "K004", "K005", "K006", "K007", "K008", "K009", "K010", "K011",
            "K012", "K013"} <= rules(findings)
    assert any(f.rule == "K008" and f.severity == "critical" for f in findings)


def test_sandbox_kit_passes_with_grade_a():
    findings, scanned, warnings = scan([str(KIT)])
    assert len(scanned) >= 6 and not warnings
    assert all(f.severity == "low" for f in findings), [f.to_dict() for f in findings]
    assert grade(score(findings)) == "A"


def test_cli_exit_codes_and_json(capsys):
    assert main([str(FIXTURES), "--format", "json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["grade"] == "F" and report["findings"]
    assert main([str(KIT)]) == 0
    assert main(["/nonexistent/path"]) == 2


def test_templated_yaml_is_skipped_with_warning(tmp_path):
    (tmp_path / "tpl.yaml").write_text("a: {{ .Values.x }}\n  b: [\n")
    findings, scanned, warnings = scan([str(tmp_path)])
    assert not findings and not scanned and len(warnings) == 1
