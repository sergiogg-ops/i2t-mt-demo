// Frontend configuration: where the browser sends API requests.
// "api" is relative to the page, so behind nginx at https://host/<dir>/ it means
// https://host/<dir>/api/, which nginx forwards to the backend.
// When served with serve.py, the API_URL environment variable overrides this file.
window.APP_CONFIG = {
  apiUrl: "api",
};
