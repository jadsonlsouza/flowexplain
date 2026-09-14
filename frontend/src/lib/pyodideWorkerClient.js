export function createWorkerClient(worker = new Worker(new URL('../workers/pyodideWorker.js', import.meta.url))) {
  let nextRequestId = 1;
  let pyodideReady = false;
  const pending = new Map();

  worker.addEventListener('message', (event) => {
    const { requestId, ok, result, error } = event.data || {};
    const entry = pending.get(requestId);

    if (!entry) {
      return;
    }

    pending.delete(requestId);
    clearTimeout(entry.timer);

    if (ok) {
      entry.resolve(result);
    } else {
      entry.reject(new Error(error || 'Erro no worker Python.'));
    }
  });

  const request = (type, payload, timeoutMs = 8000) => {
    const requestId = nextRequestId;
    nextRequestId += 1;

    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        pending.delete(requestId);
        const timeoutError = new Error('Tempo limite de execução excedido.');
        timeoutError.timedOut = true;
        reject(timeoutError);
      }, timeoutMs);

      pending.set(requestId, { resolve, reject, timer });
      worker.postMessage({ requestId, type, payload });
    });
  };

  return {
    analyzeCode(code) {
      return request('analyze', { code }, pyodideReady ? 3000 : 30000).then((result) => {
        pyodideReady = true;
        return result;
      });
    },

    generateFlowTree(code) {
      return request('flow', { code }, pyodideReady ? 5000 : 30000).then((result) => {
        pyodideReady = true;
        return result;
      });
    },

    runCode(code, stdin) {
      return request('run', { code, stdin }, pyodideReady ? 6000 : 30000)
        .then((result) => {
          pyodideReady = true;
          return result;
        })
        .catch((err) => ({
          stdout: '',
          stderr: err.message,
          timedOut: Boolean(err.timedOut),
        }));
    },

    terminate() {
      pending.forEach((entry) => {
        clearTimeout(entry.timer);
      });
      pending.clear();
      worker.terminate();
    },
  };
}
