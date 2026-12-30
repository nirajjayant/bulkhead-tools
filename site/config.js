// Edit these values once; every page reads them.
const SITE = {
  founderName: "[Your name]",
  // One or two sentences you are comfortable publishing. Check your employer's
  // outside-activity and social media policies before naming them here.
  founderBio:
    "[Two sentences on your background: years shipping model deployments in production, the scale you have worked at, what you have seen go wrong.]",
  bookingUrl: "#book", // e.g. your scheduling link
  contactEmail: "hello@example.com",
  githubUrl: "https://github.com/nirajjayant/bulkhead-tools",
};

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("[data-cfg-text]").forEach((el) => {
    el.textContent = SITE[el.dataset.cfgText] ?? el.textContent;
  });
  document.querySelectorAll("[data-cfg-href]").forEach((el) => {
    const key = el.dataset.cfgHref;
    el.href = key === "contactEmail" ? `mailto:${SITE.contactEmail}` : SITE[key] ?? el.href;
  });
  document.querySelectorAll("[data-year]").forEach((el) => (el.textContent = new Date().getFullYear()));
});
