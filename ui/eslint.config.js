import js from '@eslint/js'
import tseslint from 'typescript-eslint'
import pluginVue from 'eslint-plugin-vue'
import vueParser from 'vue-eslint-parser'

// Rule 5 and architecture section 18: kernel UI never imports app UI. The one
// sanctioned seam is the composition root, which may import only the static
// registry `src/apps/apps.ts` and hands it to the kernel by injection.
// The regexes match specifiers that climb out of src/kernel into src/apps. The
// kernel has no directory named `apps`, so `../apps` from a kernel subdirectory
// cannot mean anything else.
const APP_IMPORT_REGEX = '^((\\.\\./)+|@/|/src/)apps(/.*)?$'
const MAIN_APP_IMPORT_REGEX = '^((\\.\\./)+|@/|/src/)apps(?!/apps$)(/.*)?$'
const KERNEL_BOUNDARY_MESSAGE =
  'Kernel UI must not import app UI. Apps reach the kernel through the registry injected by main.ts.'

export default tseslint.config(
  {
    ignores: [
      'dist/**',
      'node_modules/**',
      'src/kernel/api/schema.d.ts',
      // Legacy v0.2 UI, frozen until Stage 6 deletes it.
      'src/main.js',
      'src/App.vue',
      'src/api/**',
      'src/components/**',
      'src/router/**',
      'src/store/**',
      'src/utils/**',
      'src/views/**',
      'src/legacy/**',
    ],
  },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  ...pluginVue.configs['flat/essential'],
  {
    files: ['**/*.vue'],
    languageOptions: {
      parser: vueParser,
      parserOptions: { parser: tseslint.parser, extraFileExtensions: ['.vue'], sourceType: 'module' },
    },
  },
  {
    files: ['**/*.ts', '**/*.vue'],
    rules: {
      'vue/multi-word-component-names': 'off',
      '@typescript-eslint/no-unused-vars': ['error', { argsIgnorePattern: '^_', varsIgnorePattern: '^_' }],
      // vue-tsc resolves globals, including DOM types in SFCs; no-undef cannot.
      'no-undef': 'off',
    },
  },
  {
    files: ['src/kernel/**/*.ts', 'src/kernel/**/*.vue'],
    rules: {
      'no-restricted-imports': ['error', { patterns: [{ regex: APP_IMPORT_REGEX, message: KERNEL_BOUNDARY_MESSAGE }] }],
    },
  },
  {
    files: ['src/kernel/main.ts'],
    rules: {
      'no-restricted-imports': [
        'error',
        { patterns: [{ regex: MAIN_APP_IMPORT_REGEX, message: KERNEL_BOUNDARY_MESSAGE }] },
      ],
    },
  },
)
