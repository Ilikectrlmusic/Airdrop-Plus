const PIECE = 16 * 1024 * 1024;
const TRIES = 3;
const ANSWER_MS = 8000;

/** Files whose last piece left the phone. The answer to it can get lost, and then the PC has the file already. */
const triedLast = new WeakSet();

export const pause = (ms) => new Promise((resolve) => { setTimeout(resolve, ms); });

/** Ends a request that takes too long. AbortSignal.timeout does the same, but only since iOS 16. */
export function timeLimit(ms) {
  const limit = new AbortController();
  setTimeout(() => limit.abort(), ms);
  return limit.signal;
}

const failed = (status) => Object.assign(new Error(status ? String(status) : 'network'), { status });

/** Name, size and date tell the PC which file this is, so it goes on where it stopped, even after a reload. */
const address = (file, more = {}) => `/api/upload?${new URLSearchParams({ name: file.name, size: file.size, modified: file.lastModified, ...more })}`;

async function whatArrived(file, headers) {
  const response = await fetch(address(file), { headers, signal: timeLimit(ANSWER_MS) });
  if (!response.ok) throw failed(response.status);
  return (await response.json()).data;
}

function put(url, piece, { headers, signal, onprogress }) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest(); // fetch does not report the progress of an upload
    const stop = () => xhr.abort();
    signal.addEventListener('abort', stop, { once: true });
    xhr.open('PUT', url);
    for (const [name, value] of Object.entries(headers)) xhr.setRequestHeader(name, value);
    xhr.upload.onprogress = (e) => onprogress(e.loaded);
    xhr.onload = () => (xhr.status === 200 ? resolve() : reject(failed(xhr.status)));
    xhr.onerror = xhr.onabort = () => reject(failed());
    xhr.onloadend = () => signal.removeEventListener('abort', stop);
    xhr.send(piece);
  });
}

/**
 * Sends a file in pieces and resolves when the PC has all of it. Rejects with a `status` when the PC refused,
 * without one when it did not answer.
 * @param {File} file
 * @param {{ headers: object, signal: AbortSignal, batch: number, onprogress: (bytes: number) => void,
 *   onarrived: (bytes: number) => void }} options
 *   `batch` is how many files the PC should name in its notification, 0 for none yet. `onprogress` counts what left the
 *   phone, `onarrived` what is safe on the PC.
 */
export async function upload(file, { headers, signal, batch, onprogress, onarrived }) {
  let { received, finished } = await whatArrived(file, headers);
  if (triedLast.has(file) && finished) return;
  onarrived(received);
  for (let failures = 0; ;) {
    const start = received;
    const end = Math.min(start + PIECE, file.size);
    const isLast = end === file.size;
    try {
      signal.throwIfAborted();
      if (isLast) triedLast.add(file);
      await put(address(file, { offset: start, batch: isLast ? batch : 0 }), file.slice(start, end, 'application/octet-stream'),
        { headers, signal, onprogress: (loaded) => onprogress(start + loaded) });
      if (isLast) return;
      received = end;
      onarrived(received);
      failures = 0;
    } catch (error) {
      failures += 1;
      // 409 means that this piece is here already, or that one before it is not.
      if (signal.aborted || (error.status && error.status !== 409) || failures >= TRIES) throw error;
      await pause(1000 * failures);
      ({ received, finished } = await whatArrived(file, headers));
      if (triedLast.has(file) && finished) return;
    }
  }
}

/** Throws away what the PC has of a file that will not be finished. */
export const forget = (file, headers) => fetch(address(file), { method: 'DELETE', headers }).catch(() => {});

/** "4 min" for what is left at the speed since `started`. Empty for the first moments and for short waits. */
export function timeLeft(started, sentBefore, sent, size, now = performance.now()) {
  const seconds = (now - started) / 1000;
  if (seconds < 3 || sent <= sentBefore) return '';
  const left = (size - sent) / ((sent - sentBefore) / seconds);
  if (left < 5) return '';
  return left < 90 ? `${Math.ceil(left / 10) * 10} s` : `${Math.ceil(left / 60)} min`;
}
