const activeApiControllers = new Set();
let gameConnectionsClosed = false;

async function api(path, options = {}) {
  if (gameConnectionsClosed) throw new Error('Game connections are closed');
  const controller = new AbortController();
  activeApiControllers.add(controller);
  try {
    const response = await fetch(path, {
      headers: { 'Content-Type': 'application/json' },
      ...options,
      signal: options.signal || controller.signal,
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body.detail || body.message || `HTTP ${response.status}`);
    return body;
  } catch (error) {
    console.warn(`[GAME API] ${path}`, error);
    throw error;
  } finally {
    activeApiControllers.delete(controller);
  }
}

function closeGameConnections() {
  try {
    gameConnectionsClosed = true;
    activeApiControllers.forEach(controller => controller.abort());
    activeApiControllers.clear();
  } catch (error) {
    console.warn('Game connection cleanup failed', error);
  }
}

async function stopAndHome() {
  try {
    await api('/api/mode/stop', { method: 'POST' });
  } catch (error) {
    console.warn('Mode stop failed', error);
  }
  window.location.href = '/';
}

let toastTimer = null;
function showToast(text, isError = false) {
  try {
    const toast = document.getElementById('toast');
    if (!toast) return;
    toast.textContent = text;
    toast.classList.toggle('error', isError);
    toast.classList.remove('show');
    void toast.offsetWidth;
    toast.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove('show'), 2400);
  } catch (error) {
    console.warn('Toast rendering failed', error);
  }
}
