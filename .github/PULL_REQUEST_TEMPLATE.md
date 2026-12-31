## Summary

<!-- Briefly describe what this pull request changes and why. -->

## Type of Change

- [ ] Bug fix
- [ ] New feature
- [ ] Calculation / emission factor update
- [ ] Documentation update
- [ ] Refactor / maintenance / CI

## Verification

- [ ] Backend tests pass (`pytest tests -q --tb=short` with isolated DB and empty `GEMINI_API_KEY`)
- [ ] Database migration verified on a disposable DB (if schema changed)
- [ ] Frontend lint passes (`npm run lint`)
- [ ] Frontend type checks pass (`npx tsc -p tsconfig.app.json --noEmit` and `tsconfig.node.json`)
- [ ] Frontend production build passes (`npm run build`)
- [ ] Both `en.json` and `hi.json` updated (if user-facing strings changed)

## Safety & Attribution Checklist

- [ ] No secrets, `.env` files, local databases, backups, or private documents added
- [ ] No fabricated defaults or silent calculation fallbacks introduced
- [ ] Buyer allowlist and RBAC boundaries respected
- [ ] Existing upstream attribution and license files preserved
