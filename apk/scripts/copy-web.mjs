// Copia o app web (raiz do repositório) para apk/www, que o Capacitor embute no APK.
// O app web continua sem etapa de build: os arquivos são copiados como estão.
import { cpSync, rmSync, mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const apk = join(dirname(fileURLToPath(import.meta.url)), '..');
const root = join(apk, '..');
const www = join(apk, 'www');
const ITENS = ['index.html', 'sw.js', 'manifest.webmanifest', 'css', 'js', 'vendor', 'icons'];

rmSync(www, { recursive: true, force: true });
mkdirSync(www, { recursive: true });
for (const i of ITENS) cpSync(join(root, i), join(www, i), { recursive: true });
// Versão do APK, lida pelo app para avisar quando houver APK mais novo.
const versao = process.env.APK_VERSION_NAME || 'dev';
writeFileSync(join(www, 'apk-version.json'), JSON.stringify({ versao, codigo: +(process.env.APK_VERSION_CODE || 0) }));
console.log(`App web copiado para ${www} (versão ${versao}).`);
