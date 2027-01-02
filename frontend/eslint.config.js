import js from '@eslint/js'
import prettier from 'eslint-config-prettier'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'
import { defineConfig, globalIgnores } from 'eslint/config'
import globals from 'globals'
import tseslint from 'typescript-eslint'

export default defineConfig([
  globalIgnores(['dist', 'coverage']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      js.configs.recommended,
      tseslint.configs.recommended,
      reactHooks.configs.flat.recommended,
      reactRefresh.configs.vite,
    ],
    languageOptions: {
      ecmaVersion: 2023,
      globals: globals.browser,
    },
    rules: {
      // No debugging output left in commits.
      'no-console': ['error', { allow: ['warn', 'error'] }],
      // NFR-06: never render raw HTML.
      'no-restricted-syntax': [
        'error',
        {
          selector: "JSXAttribute[name.name='dangerouslySetInnerHTML']",
          message: 'dangerouslySetInnerHTML kullanılmaz (NFR-06).',
        },
        {
          // Native date fields follow the browser's language (mm/dd/yyyy, AM/PM).
          selector: "JSXAttribute[name.name='type'] Literal[value=/^(date|datetime-local|time)$/]",
          message: 'shared/ui/Field içindeki DateInput, DateTimeInput veya TimeInput kullanın.',
        },
      ],
    },
  },
  prettier,
])
