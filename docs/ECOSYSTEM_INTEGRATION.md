# Ecosystem Integration

This repository owns the canonical public project catalog, relationship graph, and evidence-ingestion/knowledge-mapping workflow. It does not own project source code, Firebase presentation, or private application data.

## Five-phase operating model

1. **Registry:** `config/project_registry.json` is the curated public-project catalog. `config/project_relationships.json` describes typed links. `config/repositories.json` remains the independent ingestion allowlist.
2. **Research intelligence:** ingestion is restricted to enabled public repositories. Curated project metadata is distinct from event ingestion. Private project descriptions and operational state belong only in the separate private state repository.
3. **Portfolio synchronization:** the Firebase portfolio frontend and the GitHub Pages publisher consume the canonical registry through separate, explicitly documented paths. They do not independently infer project status.
4. **Engineering standards:** project evidence, limitations, lifecycle status, architecture, and reproducibility remain canonical in source repositories. This repository validates the registry and relationship graph.
5. **Publishing loop:** derived notes and social adaptations remain drafts until the existing exact-revision human approval workflow authorizes publication.

## Data ownership

| Data | Canonical owner | Public export |
|---|---|---|
| Source code and tests | Individual project repository | Source links and reviewed descriptions |
| Research methods | `research-prerequisites` | Public guide and link |
| Ingestion events and checkpoints | Private state repository | No |
| Evidence and engineering-change records | Private state repository | Only approved claim-level references |
| Public project catalog and relationship graph | This repository | Yes |
| Private project metadata | Private state repository | No, unless separately reviewed and explicitly approved |
| Website presentation | Portfolio frontend | Yes |
| Contact submissions | Portfolio backend | No |
| Social adaptations | Approval workflow | Only after exact-revision approval |

## Implemented public registry consumers

### Firebase portfolio

The private React portfolio repository consumes the public registry through `src/services/publicProjectRegistry.js`.

- It fetches `config/project_registry.json` from this repository's `main` branch using the public raw-content URL.
- It validates the schema version, project collection, required display fields, public visibility, unique project IDs, and non-empty limitations before rendering. The canonical registry CI additionally queries GitHub's repository API for every curated project and fails closed unless GitHub confirms the exact repository is public.
- `src/components/EcosystemSection.js` renders project summaries, repository links, evidence links, and stated limitations.
- The service keeps an in-memory cache for ten minutes. The app fetches the registry when it mounts; it does not continuously poll for registry changes.
- If the registry cannot be fetched or validated, the ecosystem section is omitted and the rest of the portfolio continues to render. Curated portfolio content does not depend on registry availability.
- This is a read-only public-data integration. It does not expose private repository metadata, private state, or contact submissions.

The Firebase Hosting production deployment is performed by the portfolio repository's own merge workflow. A successful deployment confirms that Hosting accepted the build; it does not by itself prove every browser-side external fetch or visual state.

### GitHub Pages profile

The `.github/workflows/publish-approved-portfolio.yml` workflow builds the static profile using `scripts/build_profile_site.py` and both canonical JSON files.

- It is manually dispatched from `main` and requires the operator to type `PUBLISH`.
- It checks out the separate private state repository with a read-only token for approved article material.
- The builder validates the registry and relationship graph, verifies relationship endpoints, and writes `project-registry.json` and `project-relationships.json` into the generated site.
- The generated site is checked for public-only project records and required limitations before the Pages artifact is deployed.
- A registry change does not automatically publish the GitHub Pages site; a separate, explicitly confirmed publication run is required.

### Synchronization semantics

The registry and graph in this repository are the source of truth. Firebase reads the registry at runtime from `main`; the GitHub Pages site receives a snapshot at its last confirmed publication. Consequently, the two surfaces can temporarily show different registry revisions until Pages is republished. The current consumers share canonical project records, but they do not share a byte-identical deployment artifact or a single deployment transaction.

## Safety invariants

- Never enable private repository ingestion as part of this integration.
- Never put private repository names, paths, source excerpts, credentials, event records, or operational state in public registry files.
- A public project description does not imply that its tests passed, it is deployed, or it has production impact.
- Project lifecycle status and evidence maturity are separate dimensions.
- Keep canonical technical details in their source repositories; link rather than copy.
- Do not deploy Firebase or GitHub Pages from generated drafts.
- Preserve the existing typed publishing confirmation and exact-revision approval gates.
- Keep the ingestion allowlist separate from the curated public project registry; listing a project does not enable polling.

## Registry change procedure

1. Update the project record and, if needed, its typed relationships in a reviewed change.
2. Run `python scripts/validate_ecosystem_registry.py` and the JSON Schema validation workflow.
3. The validator checks every exact repository coordinate against GitHub's repository API; API errors, missing repositories, owner mismatches, or non-public visibility fail the check. The workflow passes its GitHub Actions token through the environment and does not persist it.
4. Confirm each evidence URL points to the canonical source repository.
5. Merge the registry change to `main`.
6. Firebase will read the new registry on a subsequent fresh app load (subject to its in-memory cache).
7. Review and explicitly dispatch `publish-approved-portfolio.yml` with `PUBLISH` if the GitHub Pages snapshot should be updated.

This procedure keeps registry edits reviewable and avoids silently publishing a generated draft.
