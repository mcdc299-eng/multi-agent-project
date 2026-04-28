/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_EXECUTION_CONSOLE_API_BASE_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
