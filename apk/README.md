# GeoCroqui Mapas para Android (APK)

O APK embute o mesmo app web da raiz do repositório (com [Capacitor](https://capacitorjs.com)) e acrescenta
o GPS em segundo plano: o caminhamento continua gravando com a tela apagada (notificação “Caminhamento GPS”).

## Baixar e atualizar

- APK mais recente: https://github.com/leovigildo2020/geoprancha/releases/latest/download/GeoCroqui.apk
  (o link antigo `.../GeoPrancha.apk` continua funcionando)
- Para atualizar, baixe de novo e instale por cima. Os projetos salvos no aparelho são mantidos.
- O próprio app avisa quando há um APK mais novo.

## Como é gerado

`.github/workflows/apk.yml` roda a cada push na `main` que altera o app (ou manualmente, em Actions › APK Android › Run workflow):
copia o app web para `apk/www` (`scripts/copy-web.mjs`), sincroniza o projeto Android e compila o APK assinado.
O número da versão (`versionCode`) é o número da execução do workflow, sempre crescente.

Segredos necessários (Settings › Secrets and variables › Actions › New repository secret):

| Nome | Conteúdo |
|---|---|
| `APK_KEYSTORE_BASE64` | chave de assinatura `.jks` em base64 |
| `APK_KEYSTORE_PASSWORD` | senha da chave (alias `geoprancha`) |

Guarde a chave em local seguro. Se ela for perdida, os APKs novos não poderão ser instalados por cima;
será preciso desinstalar o app (exporte os projetos antes).

## Compilar localmente

Requer Node 22, JDK 21 e o Android SDK (`ANDROID_HOME`).

```bash
cd apk && npm ci && npm run sync
cd android && ./gradlew assembleDebug
```
