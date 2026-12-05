import globals from 'globals';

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
        /* Cloudflare Workers runtime */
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
    /* Browser-side JS in assets/ — all loaded together via <script> tags */
    files: ['assets/*.js'],
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: 'script',
      globals: {
        ...globals.browser,
        /* env.js */
        G7_WORKER_URL: 'readonly',
        /* auth.js */
        getSession: 'readonly',
        g7Login: 'readonly',
        g7Logout: 'readonly',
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
      }
    },
    rules: {
      'no-undef': 'error',
      'no-unused-vars': ['warn', { vars: 'all', args: 'none', caughtErrors: 'none', varsIgnorePattern: '^_' }],
    }
  },
];
