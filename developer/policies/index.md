# Policies and Standards

Every Rhizomatics product is built to the policies kept at [Rhizomatics HQ](https://hq.rhizomatics.org.uk/policies/), where each is explained in full. These are the ones that apply to MQTT products.

## Every product

- [Agent instructions](https://hq.rhizomatics.org.uk/policies/agent_instructions/): One AGENTS.md at each repo's root: HQ's block, then only what is particular to the repo. No CLAUDE.md, symlinks or copied agents.
- [Branding](https://hq.rhizomatics.org.uk/policies/branding/): The org's brand and HQ's kept apart, logo names and sizes from Home Assistant's, and what every website must have.
- [Build](https://hq.rhizomatics.org.uk/policies/build/): GitHub Actions for build and release: ci and ci-ok gates, pinned actions, release workflows, image scanning.
- [Dependabot merges](https://hq.rhizomatics.org.uk/policies/dependabot_merges/): Which Dependabot PRs an agent merges or closes without review, and which wait for the maintainer.
- [Design](https://hq.rhizomatics.org.uk/policies/design/): RFCs, design principles and roadmaps in each product repo's `docs/`, where decisions are written down, and pull requests checked against them.
- [Development](https://hq.rhizomatics.org.uk/policies/development/): How a change to a product is made and checked: recorded decisions first, tests, a running instance, the standard commands.
- [Documentation](https://hq.rhizomatics.org.uk/policies/docs/): Documentation standards and conventions
- [Documentation Toolchain](https://hq.rhizomatics.org.uk/policies/docs_toolchain/): properdocs with the `materialx` theme for Python projects; Astro Starlight for the rest.
- [Products](https://hq.rhizomatics.org.uk/policies/products/): What every product gets: a products.toml entry, GitHub features enabled, `Apache-2.0` licence, the HQ badge.
- [Project Standards](https://hq.rhizomatics.org.uk/policies/project_standards/): The baseline every repo should meet: tooling, cooldowns, shared admin workflows, Dependabot shape.
- [Release](https://hq.rhizomatics.org.uk/policies/release/): Immutable, semantically versioned releases with notes in a standard format.
- [Release workflows](https://hq.rhizomatics.org.uk/policies/release_workflows/): Workflow patterns shared by every immutable release: tag-driven, hash-pinned, least privilege, scanned-clean.
- [Secrets](https://hq.rhizomatics.org.uk/policies/secrets/): No plaintext secrets; agents reach production only through a short lease a human opens.
- [Security escalation](https://hq.rhizomatics.org.uk/policies/security_escalation/): Which security alerts reach the maintainer, and which are the platform's to fix.
- [Translations](https://hq.rhizomatics.org.uk/policies/translations/): Where an app's translations live, keeping languages in step, and spell checking without flagging other languages.

## Python

- [Python Stack](https://hq.rhizomatics.org.uk/policies/python_stack/): Preferred Python packages for new projects, with an exemplar repo and accepted alternatives.
- [Python Versions](https://hq.rhizomatics.org.uk/policies/python_versions/): Which Python versions to support, for PyPI libraries, Docker images and Home Assistant components.

## How it is delivered

- [GHCR](https://hq.rhizomatics.org.uk/policies/distributions/ghcr/): Container images on GHCR: tag-driven, multi-arch, signed and attested; a version tag is pushed once, rebuilds are revisions.
- [PyPI](https://hq.rhizomatics.org.uk/policies/distributions/pypi/): Python packages on PyPI by trusted publishing; pre-releases go to TestPyPI.
- [Website](https://hq.rhizomatics.org.uk/policies/distributions/website/): Websites and product docs on GitHub Pages, with build and deploy permissions split.
