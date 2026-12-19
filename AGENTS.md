# Repository workflow

- Work on a focused task branch created from current `main`.
- Publish through a pull request into `main`; do not directly push to `main`
  or mirror changes into the historical `frontend` branch.
- Run relevant tests and the frontend production build for application changes.
  Follow the checks and review guidance in `CONTRIBUTING.md`.
- Never merge with failing or pending required checks. Do not fabricate
  independent approval. Leave a reviewable pull request for the user unless
  merging is explicitly authorized.
- Preserve private environment files, user data, corpus/index assets and
  resumable checkpoints. Do not add them to Git or print credentials.
- Distinguish functional tests, model accuracy evaluations and live service
  validation when reporting results.
