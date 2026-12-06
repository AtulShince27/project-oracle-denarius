// One lint config for the whole repo. It enforces docs/ENGINEERING_STANDARDS.md:
// small files and functions, low complexity, no magic numbers, no plain Errors.
import js from '@eslint/js'
import tseslint from 'typescript-eslint'
import sonarjs from 'eslint-plugin-sonarjs'
import reactHooks from 'eslint-plugin-react-hooks'
import prettier from 'eslint-config-prettier'
import globals from 'globals'

const MAX_FILE_LINES = 250
const MAX_FUNCTION_LINES = 50
const MAX_COGNITIVE_COMPLEXITY = 15

export default tseslint.config(
  {
    ignores: [
      '**/node_modules/**',
      '**/dist/**',
      '**/coverage/**',
      '**/playwright-report/**',
      '**/test-results/**',
      'apps/mobile/**',
      '_to_delete/**',
      '.claude/**',
      'apps/api/_legacy/**',
      'services/**',
      '**/*.config.{js,ts}',
    ],
  },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  sonarjs.configs.recommended,
  {
    files: ['**/*.{ts,tsx}'],
    languageOptions: {
      globals: { ...globals.node, ...globals.browser },
      // Type-aware rules (floating promises) need the TypeScript program.
      parserOptions: { projectService: true, tsconfigRootDir: import.meta.dirname },
    },
    rules: {
      // Every promise is awaited, returned, .catch()-ed or explicitly `void`-ed (SonarQube S4822 / S6544).
      '@typescript-eslint/no-floating-promises': 'error',
      '@typescript-eslint/no-misused-promises': ['error', { checksVoidReturn: { attributes: false } }],
      // These SonarJS rules guess at types without TypeScript's strict null checks and flag
      // values TS already proves safe (e.g. strings from split(), `rsi: number`). tsc --strict covers them.
      'sonarjs/null-dereference': 'off',
      'sonarjs/argument-type': 'off',
      // Components deliberately return `Component | null` ("not enough data"); a union return is the contract.
      'sonarjs/function-return-type': 'off',
      // `void promise` is how no-floating-promises marks a deliberate fire-and-forget; keep the two rules consistent.
      'sonarjs/void-use': 'off',
      'max-lines': ['error', { max: MAX_FILE_LINES, skipBlankLines: true, skipComments: true }],
      'max-lines-per-function': ['error', { max: MAX_FUNCTION_LINES, skipBlankLines: true, skipComments: true }],
      'sonarjs/cognitive-complexity': ['error', MAX_COGNITIVE_COMPLEXITY],
      'no-magic-numbers': 'off',
      '@typescript-eslint/no-magic-numbers': [
        'error',
        {
          ignore: [-1, 0, 1, 2],
          ignoreArrayIndexes: true,
          ignoreDefaultValues: true,
          ignoreEnums: true,
          ignoreNumericLiteralTypes: true,
          ignoreReadonlyClassProperties: true,
          ignoreTypeIndexes: true,
          enforceConst: true,
        },
      ],
      'no-restricted-syntax': [
        'error',
        {
          selector: "ThrowStatement > NewExpression[callee.name='Error']",
          message: 'Throw an AppError with a catalogue code (apps/api/constants/errors.ts).',
        },
      ],
      '@typescript-eslint/no-unused-vars': ['error', { argsIgnorePattern: '^_', varsIgnorePattern: '^_' }],
      'sonarjs/todo-tag': 'warn',
    },
  },
  {
    files: ['apps/web/**/*.{ts,tsx}'],
    plugins: { 'react-hooks': reactHooks },
    rules: { ...reactHooks.configs.recommended.rules },
  },
  {
    // Constants files exist to hold numbers; tests assert on literal values.
    files: ['**/constants/**', '**/constants.ts', '**/*.test.{ts,tsx}', '**/test/**', '**/e2e/**'],
    rules: { '@typescript-eslint/no-magic-numbers': 'off' },
  },
  {
    files: ['**/*.test.{ts,tsx}', '**/test/**', '**/e2e/**'],
    rules: {
      'max-lines-per-function': 'off',
      'sonarjs/no-nested-functions': 'off',
      'no-restricted-syntax': 'off',
      'sonarjs/no-hardcoded-ip': 'off',
      'sonarjs/pseudo-random': 'off',
    },
  },
  prettier,
)
