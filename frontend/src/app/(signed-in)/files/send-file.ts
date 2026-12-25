type Target = { upload_url: string; upload_headers: Record<string, string> };

/**
 * Sends a file straight to the storage. Resolves to whether it arrived.
 * Uses XMLHttpRequest because fetch cannot report upload progress.
 */
export function sendFile(
  file: File,
  target: Target,
  onProgress: (percent: number) => void,
): Promise<boolean> {
  return new Promise((resolve) => {
    const request = new XMLHttpRequest();
    request.upload.onprogress = ({ loaded, total }) =>
      onProgress(Math.floor((100 * loaded) / total));
    request.onload = () => resolve(request.status >= 200 && request.status < 300);
    request.onerror = () => resolve(false);
    request.open("PUT", target.upload_url);
    for (const [name, value] of Object.entries(target.upload_headers)) {
      request.setRequestHeader(name, value);
    }
    request.send(file);
  });
}
