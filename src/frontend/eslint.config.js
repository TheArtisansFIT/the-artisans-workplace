import reactHooks from 'eslint-plugin-react-hooks';
import globals from 'globals';

export default [
  { ignores: ['dist/**', 'coverage/**', 'playwright-report/**', 'test-results/**'] },
  {
    files: ['**/*.{js,jsx,cjs,mjs}'],
    languageOptions: { parserOptions: { ecmaFeatures: { jsx: true } } },
    plugins: { 'react-hooks': reactHooks },
    rules: {
      'no-undef': 'error',
      'no-unreachable': 'error',
      'no-dupe-keys': 'error',
      'react-hooks/rules-of-hooks': 'error',
      'react-hooks/exhaustive-deps': 'error',
    },
  },
  {
    files: ['**/*.{js,jsx}'],
    ignores: ['**/*.config.js'],
    languageOptions: { globals: globals.browser },
  },
  {
    files: ['**/*.config.{js,cjs,mjs}'],
    languageOptions: { globals: globals.node },
  },
  {
    files: ['tests/**/*.{js,jsx}', '**/*.{test,spec}.{js,jsx}'],
    languageOptions: { globals: { ...globals.node, ...globals.jest } },
  },
];
