import { defineConfig } from 'eslint/config';
import eslintConfigPrettier from 'eslint-config-prettier';
import tseslint from 'typescript-eslint';

// Type-aware linting with typescript-eslint's strict and stylistic presets (tsconfig.json). They include what the
// 2026-11-22 audit asked for: a dropped promise in a spec is a step that may not have happened before the next one,
// so every promise is awaited, returned or explicitly `void`ed (no-floating-promises, no-misused-promises,
// await-thenable). Violations that existed when the presets were switched on are recorded in
// eslint-suppressions.json: they don't fail `npm run lint`, but any new one does. Rewritten code sheds its entries;
// drop them with `npx eslint . --prune-suppressions`. Never add entries by hand.
export default defineConfig(
  { ignores: ['node_modules/', 'playwright-report/', 'test-results/'] },
  {
    files: ['**/*.ts'],
    extends: [tseslint.configs.strictTypeChecked, tseslint.configs.stylisticTypeChecked],
    languageOptions: { parserOptions: { projectService: true, tsconfigRootDir: import.meta.dirname } },
  },
  eslintConfigPrettier,
);
