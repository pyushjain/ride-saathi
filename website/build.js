import { mkdir, copyFile, cp, rm } from 'node:fs/promises';

// Only public assets belong in the deployment output, never credentials or API code.
await rm('public', { recursive: true, force: true });
await mkdir('public');
for (const file of ['index.html', 'styles.css', 'script.js', 'analytics.js']) {
  await copyFile(file, `public/${file}`);
}
await cp('download', 'public/download', { recursive: true });
