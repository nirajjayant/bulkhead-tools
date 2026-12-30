# Bulkhead: tools for contained, cost-efficient AI agents

| Path | What it is |
|---|---|
| [`products/boxcheck/`](products/boxcheck/) | CLI that scores Dockerfiles, Compose files and Kubernetes manifests for agent containment |
| [`products/sandbox-kit/`](products/sandbox-kit/) | Hardened agent sandbox templates with an allowlisting egress proxy |
| [`site/`](site/) | Website and the Agent Cost Calculator (static, no build step) |

## Quick start

```bash
pip install ./products/boxcheck
```

```bash
boxcheck ./path/to/your/deploy
```

## Development

```bash
pip install -e "products/boxcheck[dev]" && pytest products/boxcheck
```

```bash
node --test site/calc-core.test.js
```

```bash
python3 -m http.server 8000 --directory site
```

## License

MIT. See [LICENSE](LICENSE).
