# Releasing safely

1. **Work on a branch**, not on main: `git checkout -b change-name`, push it. Vercel builds a separate test link for every branch; open it and try the change (the test link uses the same database, so use a test order).
2. **GitHub checks** (typecheck, worker syntax, design files) run on every push. Merge only when they are green.
3. **Designs:** on the PC run `python tools/frame_regression.py check`. Fix anything it lists, or approve an intended change with `approve <name>`.
4. **Merge to main** to go live (Vercel deploys in about 4 minutes). Worker and design files are copied to `C:\invite_worker`; the worker restarts itself when `worker.py` changes.
5. **After a release** look at Admin > Setup and Admin > Numbers, and send yourself a test alert.

Back up the small PC-only files now and then: `python tools/backup_export.py D:\backups`.
