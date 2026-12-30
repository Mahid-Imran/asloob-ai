# Oracle Always Free migration assessment

Measured on 27 December 2026. This is a feasibility assessment, not a deployed or validated Oracle installation.

Status update on 31 December 2026: account and VCN/subnet setup were performed through the user's Oracle console. Creating an Ubuntu A1 instance with 2 OCPUs, 12 GB RAM and a 150 GB balanced boot disk in Batam AD-1 returned an out-of-capacity error. No running Oracle VM or completed data migration has been verified. The PC deployment was subsequently returned to local-only use. Do not describe Oracle hosting as completed or select a paid replacement without separate authorization.

| Existing resource | Observed use |
| --- | --- |
| Live Qdrant storage | 37,961,880 KiB (36.20 GiB) |
| Writing-model folder | 2.33 GiB |
| Semantic assets folder | 2.12 GiB |
| Account/report workspace | 0.01 GiB |
| Qdrant resident memory | 8.597 GiB of its 9 GiB container limit |
| Python API resident memory | 0.49 GiB at inspection |
| Idle writing-server resident memory | 0.11 GiB; this excludes loaded generation working memory |

These folder sizes exclude Docker images, build caches, OS storage, model caches outside these folders, snapshots and migration staging. Resident memory does not predict peak inference, recovery or concurrent-job memory.

Oracle currently documents 2 OCPUs and 12 GB RAM for Always Free A1, with 200 GB total boot/block storage in the home region. Capacity is not guaranteed and idle instances may be reclaimed. The current 9 GiB Qdrant plus 5 GiB writing-container limits already exceed this VM's physical memory before Python, embeddings, verifier and OS. Do not deploy the unchanged stack and promise full-service capacity.

## Migration gates

1. User completes Oracle account registration, identity/card verification and terms privately. Retain a free account and select only resources explicitly within Always Free eligibility. Do not upgrade or fall back to paid shapes if capacity is unavailable.
2. Inspect the actual tenancy allowance and available A1 capacity before creating an Ubuntu ARM64 VM. Confirm total disk allocations, including the boot disk, stay within the free allowance. No paid resources have been created by this assessment.
3. Validate ARM64 builds for Qdrant, Python/PyTorch, ONNX and llama.cpp. The Windows runtime executables cannot be copied as Linux executables. Keep the pinned source revisions and use platform-compatible builds.
4. Test a smaller Qdrant resident-memory budget using on-disk data and existing full collections; serialize expensive analysis/generation and measure peak memory. Do not reduce corpus coverage silently. Reject this VM option if recovery or inference cannot operate safely within its resource limits.
5. Plan a consistent Qdrant snapshot/export and SQLite backup after jobs finish; do not copy a live database directory as a migration backup. Allow disk space for both snapshots and restoration. Preserve the PC installation for rollback.
6. Securely transfer only required assets and approved account data to the chosen VM after access is configured. Secrets stay outside Git and browser bundles. Do not paste passwords, private SSH keys or API signing keys into chat.
7. Keep Qdrant and model ports private. Configure persistent storage, service restarts, HTTPS, backups and same-origin API routing. A stable backend hostname requires a separate plan: a temporary Quick Tunnel address still changes after restart.
8. Verify exact/semantic counts, real PDF analysis, reviewed DOCX export, Google sign-in and SMTP delivery on staging. Google/SMTP reachability and credentials must be tested on the VM; success on the PC is not evidence of cloud delivery.
9. Switch Amplify only after successful resource and functional checks; retain an explicit rollback path. Re-test with the laptop disconnected before claiming laptop-independent operation.

Sources:
- https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm
- https://docs.oracle.com/en-us/iaas/Content/GSG/Tasks/signingup_topic-Sign_Up_for_Free_Oracle_Cloud_Promotion.htm

The next dependency is an accessible Oracle tenancy and its actual capacity/limits. No account, VM, data migration or public DNS change has been completed.
