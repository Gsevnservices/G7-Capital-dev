import globals from 'globals';
import html from 'eslint-plugin-html';

/* Shared browser + app globals for inline <script> and assets/*.js */
var appGlobals = {
  ...globals.browser,
  /* env.js */
  G7_WORKER_URL: 'readonly',
  act: 'readonly',
  actChange: 'readonly',
  ACT_EL: 'readonly',
  ACT_CHECKED: 'readonly',
  /* auth.js */
  getSession: 'readonly',
  getToken: 'readonly',
  clearToken: 'readonly',
  g7Login: 'readonly',
  g7Logout: 'readonly',
  g7ValidateSession: 'readonly',
  requireAuth: 'readonly',
  syncToKV: 'readonly',
  syncFromKV: 'readonly',
  g7Save: 'readonly',
  /* scout.js cross-file exports */
  scoutKey: 'readonly',
  scoutBucket: 'readonly',
  stageLabel: 'readonly',
  displayName: 'readonly',
  migrateUnscopedScoutKeys: 'readonly',
  loadScoutStateFromServer: 'readonly',
  scoutScheduleSave: 'readonly',
  parseCheckinPatch: 'readonly',
  applyPatchToStoredPlan: 'readonly',
  repairOrphanedScoutResult: 'readonly',
  speakableMoney: 'readonly',
  speakableName: 'readonly',
  escHtml: 'readonly',
  scoutSafeUrl: 'readonly',
  scoutNewsFlatItems: 'readonly',
  scoutNewsLoad: 'readonly',
  reportAnalysisFailure: 'readonly',
  scoutOpenUpgrade: 'readonly',
  scoutCheckBilling: 'readonly',
  scoutClearLocalState: 'readonly',
  scoutHandleLimit: 'readonly',
  /* pipeline.js cross-file exports */
  pipelineClearState: 'readonly',
  pipelineAddPerson: 'readonly',
  pipelineAddAnonymous: 'readonly',
  pipelineSetStatus: 'readonly',
  pipelineWeekStats: 'readonly',
  pipelineFetchMsgLang: 'readonly',
  pipelineDue: 'readonly',
  pipelineAll: 'readonly',
  pipelineNotContacted: 'readonly',
  waPhone: 'readonly',
  pipelineDeletePerson: 'readonly',
  pipelineExportCsv: 'readonly',
  /* CDN libraries */
  G7_PROXY_URL: 'readonly',
  ALEX_MASTER_PROMPT: 'readonly',
  SCOUT_MASTER_PROMPT: 'readonly',
  SCOUT_SYSTEM_PROMPT: 'readonly',
  marked: 'readonly',
  pdfjsLib: 'readonly',
  Paddle: 'readonly',
  Razorpay: 'readonly',
  /* Node.js module guard */
  module: 'readonly',
  /* scout.js cross-file exports (used in HTML inline scripts) */
  SCOUT_WORKER: 'readonly',
  buildScoutUserMessage: 'readonly',
  calculateHealthScore: 'readonly',
  callScoutCheckin: 'readonly',
  callScoutRaw: 'readonly',
  extractAndSaveInsight: 'readonly',
  isCheckinEntry: 'readonly',
  readSSEStream: 'readonly',
  saveScoutResult: 'readonly',
  saveScoutStateToServer: 'readonly',
  scoutSessionExpired: 'readonly',
  speakable: 'readonly',
  updateStreak: 'readonly',
  btBucketFor: 'readonly',
  showUpgradeModal: 'readonly',
  /* pipeline.js cross-file exports (used in HTML inline scripts) */
  pipelineDaysSince: 'readonly',
  pipelineDisplayName: 'readonly',
  pipelineLoad: 'readonly',
  pipelineLoadFromServer: 'readonly',
  pipelineSave: 'readonly',
  /* scout-site.js */
  SCOUT_SITE: 'readonly',
  /* CDN: qrcode-generator */
  qrcode: 'readonly',
};

export default [
  {
    /* Ignore bulky prompt files and node_modules */
    ignores: ['node_modules/**', 'assets/alex-master-v1.js', 'assets/scout-master-v1.js']
  },
  {
    /* Cloudflare Worker */
    files: ['cloudflare-worker.js'],
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: 'module',
      globals: {
        ...globals.es2021,
        crypto: 'readonly',
        TextEncoder: 'readonly',
        TextDecoder: 'readonly',
        Response: 'readonly',
        Request: 'readonly',
        Headers: 'readonly',
        URL: 'readonly',
        URLSearchParams: 'readonly',
        ReadableStream: 'readonly',
        WritableStream: 'readonly',
        TransformStream: 'readonly',
        fetch: 'readonly',
        caches: 'readonly',
        console: 'readonly',
        setTimeout: 'readonly',
        clearTimeout: 'readonly',
        atob: 'readonly',
        btoa: 'readonly',
        AbortController: 'readonly',
        AbortSignal: 'readonly',
        structuredClone: 'readonly',
        queueMicrotask: 'readonly',
        navigator: 'readonly',
        performance: 'readonly',
        Uint8Array: 'readonly',
      }
    },
    rules: {
      'no-undef': 'error',
      'no-unused-vars': ['warn', { vars: 'all', args: 'none', caughtErrors: 'none', varsIgnorePattern: '^_' }],
    }
  },
  {
    /* Browser-side JS in assets/ */
    files: ['assets/*.js'],
    languageOptions: { ecmaVersion: 2022, sourceType: 'script', globals: appGlobals },
    rules: {
      'no-undef': 'error',
      'no-unused-vars': ['warn', { vars: 'all', args: 'none', caughtErrors: 'none', varsIgnorePattern: '^_' }],
    }
  },
  {
    /* Inline <script> in HTML files */
    files: ['scout/*.html', 'login.html'],
    plugins: { html },
    languageOptions: { ecmaVersion: 2022, sourceType: 'script', globals: appGlobals },
    rules: {
      'no-undef': 'error',
      'no-unused-vars': 'off',  /* inline scripts assign to globals constantly */
    }
  },
];
