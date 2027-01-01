"""The GFW7 suite (0.9.16, plan: GameForge Web) — the deployment.

GFW0's plan said "publish through GitHub Pages"; the reality the owner
hit: branch deployment only offers / (root) or /docs, so web/ cannot be
selected in that dropdown. The deployment therefore runs through
GitHub Actions — .github/workflows/deploy-web.yml serves exactly web/
as the site root, owner-controlled (a push under web/, or a manual
run). These checks pin that workflow's shape so the deployment cannot
quietly become something else (the wrong folder, an over-broad
trigger, floating action versions, write-everything permissions)."""
from pathlib import Path

import ruamel.yaml

REPO = Path(__file__).resolve().parents[1]
WORKFLOW = REPO / ".github" / "workflows" / "deploy-web.yml"


def workflow():
    return ruamel.yaml.YAML(typ="safe").load(WORKFLOW.read_text(encoding="utf-8"))


class TestPagesWorkflow:
    def test_deploys_exactly_web_as_the_site_root(self):
        w = workflow()
        steps = w["jobs"]["deploy"]["steps"]
        upload = next(s for s in steps if "upload-pages-artifact" in str(s.get("uses", "")))
        assert upload["with"]["path"] == "web", \
            "the Pages artifact must be the web/ folder — nothing else ships"
        assert any("deploy-pages" in str(s.get("uses", "")) for s in steps), \
            "the workflow must end in actions/deploy-pages"

    def test_publishing_is_owner_controlled(self):
        """A deploy runs only on the owner's push under web/ (or this
        workflow file), or a manual run — never on unrelated changes."""
        w = workflow()
        on = w[True] if True in w else w["on"]
        push = on["push"]
        assert push["branches"] == ["main"]
        assert set(push["paths"]) == {"web/**", ".github/workflows/deploy-web.yml"}
        assert "workflow_dispatch" in on, "the manual run must stay available"

    def test_least_privilege_permissions(self):
        w = workflow()
        assert w["permissions"] == {"contents": "read", "pages": "write",
                                    "id-token": "write"}

    def test_actions_are_pinned_to_major_versions(self):
        """No floating refs (latest/main) — a deploy must be reproducible."""
        w = workflow()
        uses = [str(s["uses"]) for s in w["jobs"]["deploy"]["steps"] if "uses" in s]
        assert uses, "no actions found — the parse is wrong"
        for ref in uses:
            assert "@" in ref and ref.split("@")[1].startswith("v"), \
                f"unpinned action reference: {ref}"

    def test_readme_documents_the_site_and_its_deployment(self):
        r = (REPO / "README.md").read_text(encoding="utf-8")
        assert "https://kn-weather.github.io/GameForge/" in r, \
            "the README must state the live URL"
        assert "GitHub Actions" in r, \
            "the README must say the site deploys through the workflow"
