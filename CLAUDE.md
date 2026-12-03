# CLAUDE.md — guia do projeto GeoCroqui Mapas

App web estático (sem build, sem framework) de GIS + CAD chamado **GeoCroqui Mapas** (antigo GeoPrancha) em **português do Brasil**, publicado no GitHub Pages como PWA. Usuário principal: engenheiro florestal que faz plantas topográficas, PRAD, ASV e medições de campo no Cerrado (SIRGAS 2000 / UTM).

## Regras de ouro

- **Interface sempre em pt-BR.** Termos técnicos brasileiros: vértice, azimute, rumo, memorial descritivo, carimbo, prancha, SRC, fuso, MC.
- **Sem etapa de build.** O navegador carrega os arquivos como estão. Não introduza npm, bundler ou TypeScript sem pedido explícito.
- **Leveza e facilidade de uso** vêm antes de recursos avançados. O público é iniciante em CAD/GIS.
- **Ao alterar qualquer arquivo carregado pelo app, aumente `VERSION` em `sw.js`** (ex.: `gp-app-v2` → `gp-app-v3`). Se o arquivo for novo, adicione-o também à lista `SHELL`. Sem isso, os celulares continuam com a versão antiga em cache.
- Bibliotecas ficam em `vendor/` (cópias locais, necessárias para o modo offline). Não troque por links de CDN.
- Rode `python3 tests/smoke_test.py` antes de concluir. Ele simula os servidores de mapas e o GPS, então não precisa de internet.

## Estrutura

```
index.html          marcação da interface (faixa de ferramentas, painéis, compositor) + ordem dos scripts
css/app.css         tema claro/escuro via tokens em :root (não use cores literais fora dos tokens)
js/core.js          utilidades, SRC (proj4), estado S, mapa OpenLayers, estilos/rótulos, camadas,
                    interações de desenho, histórico (desfazer), painel da feição, memorial, modal
js/io.js            importação (SHP/KML/GeoJSON/GPX/CSV/GeoTIFF/GeoPDF/world file), entrada por azimute,
                    exportação (SHP e DBF com escritores próprios, DXF R12, KML, GeoJSON, CSV),
                    renderização fora da tela e GeoTIFF
js/layout.js        compositor de impressão: elementos em mm, desenho em canvas, PDF via jsPDF,
                    GeoPDF (injeta /VP /Measure /GEO no PDF e reconstrói a tabela xref)
js/symbology.js     simbologia: estilo efetivo (camada + categoria + _st da feição), formatos de ponto,
                    hachuras, tipos de linha, estilos prontos, desenho de símbolos para legenda/prévias
js/identify.js      ferramenta Informações (ⓘ): popup com atributos “campo: valor” e medidas da geometria
js/gps.js           caminhamento GPS (por vértice com média ponderada, contínuo com filtros), painel de campo
js/offline.js       registro do service worker, instalação PWA, download de tiles para uso offline
js/projects.js      Meus projetos: vários projetos no IndexedDB (salvamento automático, rasters incluídos),
                    arquivo .geocroqui.json com imagens embutidas (lê também .geoprancha.json)
js/main.js          ligação da interface (ações, teclado, abas), projeto de exemplo, inicialização
sw.js               cache do app (página e código sempre do mesmo cache da versão) e cache de tiles
tools/build_single.py  gera dist/GeoCroqui.html em arquivo único (sem GPS/offline)
tests/smoke_test.py    teste de ponta a ponta com Playwright
apk/                   app Android (Capacitor) que embute o app web; gerado por .github/workflows/apk.yml
```

Os scripts são clássicos (não são módulos ES) e compartilham o escopo global. **A ordem em `index.html` importa:** core → io → layout → symbology → identify → gps → offline → projects → main.

## Conceitos-chave

- **Estado global `S`:** `S.crs` (SRC do projeto), `S.layers` (camadas; `type:'vector'|'raster'`), `S.activeId`, `S.layout`.
- **Geometrias:** sempre no SRC do projeto (`S.crs`). Ao trocar o SRC (`setCRS`), todas as feições são transformadas.
- **Medidas:**
  - SRC em metros (UTM ou `LOCAL`): cálculo plano.
  - SRC geográfico ou 3857: cálculo geodésico (`ol.sphere`).
  - Use sempre `dist()`, `azim()`, `gArea()` e `gLength()`.
- **Propriedades internas de feição** começam com `_` (`_fid`, `_kind` = `texto`|`cota`, `_tam`, `_rot`, `_st` = estilo próprio da feição) e nunca são exportadas.
- **Simbologia:** `L.style` guarda o símbolo da camada (`stroke`, `width`, `dash`, `fill`, `fillOp`, `fillPattern`, `pointShape`, `pointFill`, `pointStroke`, `pointSize`) e o modo `symMode` (`unico`|`categorizado`, com `catField` e `cats`). Use `effStyle(L,f)` para o estilo final e `drawSym()` para desenhar símbolos em canvas.
- **Tela de toque (`TOUCH` em `core.js`):** dicas sem atalhos de teclado (`HINTS_TOUCH`) e barra de edição `#editbar` (`renderEditBar()`) com Desfazer/Refazer, Concluir/Cancelar/Apagar último, Vértices/Mover/Excluir e Remover vértice (`S.delVtx`). A entrada por distância/azimute e E/N (`#cadbar`) abre pelo botão **Distância e azimute** da faixa Desenhar (`toggleDistAz()`, `S.cadOpen`); no toque ocupa uma linha só e alterna Az ↔ E/N. Ao criar um comando de teclado, ofereça também o botão equivalente na barra.
- **Histórico:** `commit()` grava um snapshot depois de cada alteração. Chame-o após qualquer edição de feições.
- **Estilo de camada (`L.style`):** controla também os rótulos automáticos. Depois de alterar, chame `styleChanged(L)`.
- **Compositor:** unidades em milímetros. `drawLayout(ctx, k)` desenha com `k` = pixels por mm, e o mesmo código serve para a pré-visualização e a exportação. O zoom da pré-visualização (`LS.view`, barra `#layZoom`) só muda a vista; o modo **Visualizar** (`LS.look`) trava os elementos: um dedo percorre e a pinça amplia (`viewGesture`). No modo edição, pinça com dois dedos fora do quadro do mapa também amplia a vista e desfaz o arraste iniciado.
- **GPS:** pontos guardados em lon/lat (WGS 84) e convertidos para `S.crs` apenas na exibição e ao salvar. A sessão é persistida em `localStorage` (`geoprancha:gps`). O GPS exige HTTPS ou localhost.
- **Persistência:** `scheduleSave()` → `persistProject()` grava o projeto aberto (`S.projId`) no IndexedDB `geoprancha` (stores `projetos` e `meta`), inclusive os blobs das camadas raster. O `localStorage` só é usado como reserva. O arquivo `.geoprancha.json` leva as imagens em base64.

## Testes

```bash
pip install playwright && python -m playwright install chromium
python3 tests/smoke_test.py --shots   # capturas em tests/output/
```

Se o Chromium do Playwright não puder ser baixado no ambiente, ao menos rode `node --check js/*.js sw.js`.

## Cuidados

- **Atualização do app:** o `sw.js` serve página e código sempre do cache da própria versão (nunca mistura versões) e baixa a versão nova com `cache:'reload'`, contornando o cache HTTP de 10 min do GitHub Pages. Quando o novo service worker assume, `offline.js` salva o projeto e recarrega a página. Não volte para “rede primeiro” só no HTML: isso misturava versões.

- **Importar GeoPDF:** `importGeoPDF` (io.js) lê /VP /Measure /GEO com um leitor mínimo de objetos PDF (inclui object streams) e desenha a página com pdf.js 3.11 (`vendor/pdf.min.js`, carregado só quando preciso, sempre com `isEvalSupported:false` por causa da CVE-2024-4367). A imagem é reamostrada para o SRC do PDF (ou fuso UTM SIRGAS se o PDF for geográfico) e entra por `addRaster`.
- O GeoPDF depende do formato do PDF gerado pelo jsPDF 2.5.1. Se atualizar o jsPDF, rode o teste da prancha GeoPDF.
- Mapas Google podem bloquear CORS. O app tenta um “modo compatível” automaticamente (`noCorsKeys` em `core.js`), e nesse caso a exportação de imagem com esse fundo falha.
- **APK Android:** não edite `apk/www` (cópia gerada). Código que só vale no APK usa `NATIVE` (definido em `gps.js`); no APK o GPS usa o plugin `BackgroundGeolocation` (grava com a tela apagada). No APK, `download()` grava no cache e abre o Compartilhar (`@capacitor/filesystem` + `@capacitor/share`), o botão Voltar é tratado em `offline.js` e o filtro `accept` dos seletores de arquivo é removido (o Android esconderia .shp, .gpx…). A janela ocupa só a área fora das barras do sistema (`adjustMarginsForEdgeToEdge`). Detalhes em `apk/README.md`.
- **Nome antigo:** o app se chamava GeoPrancha. Identificadores internos continuam com `geoprancha` de propósito (repositório e endereço do GitHub Pages, `appId` Android, alias da chave, IndexedDB e chaves `geoprancha:*` do localStorage, caches `gp-*`): mudá-los perderia os projetos salvos ou impediria a atualização do APK por cima. Projetos salvos marcam `app:'GeoCroqui'`, e os antigos (`'GeoPrancha'`) continuam aceitos. O ícone vem de `icons/logo.svg`.
- Não habilite download em massa de tiles de OSM, OpenTopoMap ou Carto: as políticas desses serviços proíbem (`NO_BULK` em `offline.js`).
