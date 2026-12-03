"""Teste de fumaça do GeoCroqui Mapas (Playwright + Chromium).

Uso:
    pip install playwright && python -m playwright install chromium
    python3 tests/smoke_test.py            # sobe um servidor local e testa
    python3 tests/smoke_test.py --shots    # também salva capturas em tests/output/

Cobre: carregamento sem erros, desenho, exportações (SHP/DXF/KML/GeoJSON/CSV),
prancha PDF/GeoPDF, caminhamento GPS simulado (por vértice e contínuo) e abertura offline.
Os servidores de mapas são simulados (tiles verdes), então o teste roda sem internet.
"""
import asyncio, base64, functools, http.server, os, pathlib, sys, threading, zlib, struct
from playwright.async_api import async_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / 'tests' / 'output'
SHOTS = '--shots' in sys.argv
CHROME = os.environ.get('CHROME_PATH')  # opcional: caminho de um Chromium já instalado

def png_tile():
    w = h = 256; raw = b''.join(b'\x00' + bytes((60, 140, 70)) * w for _ in range(h))
    def chunk(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b'')
TILE = png_tile()

def serve():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    handler.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f'http://127.0.0.1:{srv.server_address[1]}/'

async def main():
    srv, url = serve(); OUT.mkdir(parents=True, exist_ok=True); fails = []
    def check(cond, msg):
        print(('OK   ' if cond else 'FALHA') + ' ' + msg)
        if not cond: fails.append(msg)
    async with async_playwright() as p:
        b = await p.chromium.launch(**({'executable_path': CHROME} if CHROME else {}))
        ctx = await b.new_context(viewport={'width': 1366, 'height': 860}, accept_downloads=True,
                                  permissions=['geolocation'], geolocation={'latitude': -13.497, 'longitude': -48.302, 'accuracy': 4})
        async def route(r):
            u = r.request.url
            if u.startswith(url): return await r.continue_()
            if any(h in u for h in ('arcgisonline', 'google.com', 'openstreetmap', 'opentopomap', 'cartocdn')):
                return await r.fulfill(status=200, body=TILE, headers={'Content-Type': 'image/png', 'Access-Control-Allow-Origin': '*'})
            await r.abort()
        await ctx.route('**/*', route)
        pg = await ctx.new_page(); errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(url); await pg.wait_for_timeout(2500)
        check(await pg.evaluate('S.layers.length') >= 3, 'app carrega com o exemplo')
        check(await pg.evaluate('async()=>!!(await navigator.serviceWorker.ready).active'), 'service worker ativo')

        # desenho por entrada CAD
        area = await pg.evaluate('''()=>{ setTool('poligono'); const c=map.getView().getCenter(); cadAppend(c);
            const add=(d,az)=>{const q=lastFixed(); cadAppend([q[0]+d*Math.sin(az*RAD),q[1]+d*Math.cos(az*RAD)]);};
            add(100,90); add(50,180); add(100,270); I.draw.finishDrawing(); setTool('select');
            const f=activeLayer().source.getFeatures().slice(-1)[0]; return gArea(f.getGeometry()); }''')
        check(abs(area - 5000) < 0.01, f'polígono por distância/azimute = {area:.2f} m²')

        # simbologia: estilo pronto, categorizado, formato de ponto, estilo por feição
        await pg.evaluate("openSymbology(S.layers[0])"); await pg.wait_for_timeout(300)
        await pg.click('#symBody [data-tab=prontos]'); await pg.click('[data-preset="1"]'); await pg.wait_for_timeout(200)
        check(await pg.evaluate("S.layers[0].style.fillPattern==='diagonal'"), 'estilo pronto (APP com hachura) aplicado')
        await pg.click('.modal .foot .primary')
        bf = await pg.evaluate("S.layers.findIndex(L=>L.name.startsWith('Benfeitorias'))")
        await pg.evaluate(f"openSymbology(S.layers[{bf}])"); await pg.click('#symBody [data-tab=categorias]')
        await pg.select_option('#catField', 'nome'); await pg.click('#catBuild'); await pg.wait_for_timeout(200)
        check(await pg.evaluate(f"S.layers[{bf}].style.symMode==='categorizado' && S.layers[{bf}].style.cats.length===2"), 'simbologia categorizada por campo')
        await pg.click('#symBody [data-tab=simbolo]'); await pg.select_option('#spointShape', 'estrela'); await pg.wait_for_timeout(200)
        check(await pg.evaluate(f"S.layers[{bf}].style.pointShape==='estrela'"), 'formato de ponto (estrela)')
        await pg.click('.modal .foot .primary')
        await pg.evaluate("const f=S.layers[1].source.getFeatures()[0]; f.set('_st',{stroke:'#00ff00',width:6}); commit();")
        check(await pg.evaluate("legendItems().some(i=>i.label==='Estrada vicinal' && i.sym.width===6)"), 'estilo por feição aparece na legenda')
        if SHOTS: await pg.screenshot(path=str(OUT / 'simbologia.png'))

        # ferramenta Informações (ⓘ)
        await pg.click('[data-tab=desenhar]'); await pg.click('.rpanel[data-panel=desenhar] [data-tool=info]')
        px = await pg.evaluate("(()=>{ const f=S.layers[0].source.getFeatures()[0]; const c=f.getGeometry().getInteriorPoint().getCoordinates(); const p=map.getPixelFromCoordinate(c); const r=map.getTargetElement().getBoundingClientRect(); return [r.left+p[0], r.top+p[1]]; })()")
        await pg.mouse.click(px[0], px[1]); await pg.wait_for_timeout(500)
        html = await pg.evaluate("document.querySelector('.idpop')?.innerHTML||''")
        check('<b>nome:</b> Fazenda Exemplo' in html and '<b>Área:</b>' in html, 'popup de Informações com campo: valor e área')
        if SHOTS: await pg.screenshot(path=str(OUT / 'informacoes.png'))
        await pg.evaluate("setTool('select')")

        async def dl(js):
            async with pg.expect_download(timeout=90000) as d: await pg.evaluate(js)
            v = await d.value; path = OUT / v.suggested_filename; await v.save_as(path); return path
        for fmt in ('shp', 'dxf', 'kml', 'geojson', 'csv'):
            f = await dl(f"doExportVector('{fmt}','visiveis','proj',true)"); check(f.stat().st_size > 100, f'exporta {fmt}')
        await pg.evaluate('openLayout()'); await pg.wait_for_timeout(1500)
        for k in ('pdf', 'geopdf'):
            f = await dl(f"exportLayout('{k}')"); data = f.read_bytes()
            check(data.startswith(b'%PDF') and (k == 'pdf' or b'/GPTS' in data), f'prancha {k}')
            if k == 'geopdf': geopdf = f

        # arrastar dentro do quadro do mapa desloca o conteúdo, não o quadro; pinça troca a escala
        g0 = await pg.evaluate("(()=>{const e=elById('mapa');return {x:e.x,y:e.y,c:layCenter().slice(),s:LY().scale};})()")
        bx = await pg.evaluate('''(()=>{const e=elById('mapa'),r=$('#layCanvas').getBoundingClientRect(),f=LS.k/LS.dpr;
            return [r.left+(e.x+e.w/2)*f, r.top+(e.y+e.h/2)*f, f];})()''')
        await pg.mouse.move(bx[0], bx[1]); await pg.mouse.down(); await pg.mouse.move(bx[0] + 60, bx[1] + 40, steps=5); await pg.mouse.up()
        g1 = await pg.evaluate("(()=>{const e=elById('mapa');return {x:e.x,y:e.y,c:layCenter().slice()};})()")
        check(g1['x'] == g0['x'] and g1['y'] == g0['y'] and g1['c'] != g0['c'], 'prancha: arrastar move o conteúdo do mapa, não o quadro')
        sc = await pg.evaluate('''(()=>{const cv=$('#layCanvas'),r=cv.getBoundingClientRect(),e=elById('mapa'),f=LS.k/LS.dpr,cx=r.left+(e.x+e.w/2)*f,cy=r.top+(e.y+e.h/2)*f;
            const ev=(t,id,x)=>cv.dispatchEvent(new PointerEvent(t,{pointerId:id,pointerType:'touch',clientX:x,clientY:cy,bubbles:true}));
            ev('pointerdown',11,cx-20); ev('pointerdown',12,cx+20); ev('pointermove',11,cx-60); ev('pointermove',12,cx+60); ev('pointerup',11,cx-60); ev('pointerup',12,cx+60);
            return LY().scale;})()''')
        check(sc < g0['s'], f"prancha: pinça aproxima (1:{g0['s']} → 1:{sc})")
        # zoom da vista: amplia sem mexer em nada; no modo Visualizar arrastar só percorre
        snap = "JSON.stringify(LY().els.map(e=>[e.x,e.y,e.w,e.h]))+'|'+LY().scale+'|'+layCenter().join(',')"
        before = await pg.evaluate(snap); w0 = await pg.evaluate("$('#layCanvas').offsetWidth")
        await pg.click('[data-lz=in]'); await pg.click('[data-lz=in]'); await pg.wait_for_timeout(300)
        z = await pg.evaluate("({w:$('#layCanvas').offsetWidth,look:LS.look,pct:$('#lzPct').textContent})")
        r = await pg.evaluate("(()=>{const r=$('#layStage').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2];})()")
        await pg.mouse.move(r[0], r[1]); await pg.mouse.down(); await pg.mouse.move(r[0] - 80, r[1] - 60, steps=5); await pg.mouse.up()
        scr = await pg.evaluate("$('#layStage').scrollLeft")
        after = await pg.evaluate(snap)
        check(z['w'] > w0 * 1.8 and z['look'] and z['pct'] == '200%' and after == before and scr > 0, f"prancha: zoom da vista {z['pct']} sem mover elementos, arrastar percorre")
        await pg.click('[data-lz=fit]'); await pg.click('[data-lz=look]')
        check(await pg.evaluate("$('#layCanvas').offsetWidth") == w0 and not await pg.evaluate('LS.look'), 'prancha: Ajustar volta a 100% e modo edição')
        await pg.evaluate('closeLayout()')

        # GeoPDF gerado pela própria prancha volta como imagem de fundo no lugar certo
        nr = await pg.evaluate("S.layers.filter(L=>L.type==='raster').length")
        await pg.set_input_files('#fileImport', str(geopdf))
        await pg.wait_for_function(f"S.layers.filter(L=>L.type==='raster').length>{nr}", timeout=60000)
        ok = await pg.evaluate("""(()=>{ const R=S.layers.find(L=>L.type==='raster'&&/\\.?geo|prancha/i.test(L.name))||S.layers.filter(L=>L.type==='raster').pop();
            const e=R.src.extent, p=S.layers.find(L=>L.type==='vector'&&L.source.getFeatures().some(f=>f.getGeometry().getType()==='Polygon')).source.getExtent();
            return {inside:e[0]<=p[0]&&e[1]<=p[1]&&e[2]>=p[2]&&e[3]>=p[3], code:R.src.code, crs:S.crs, w:e[2]-e[0]}; })()""")
        check(ok['inside'] and ok['code'] == ok['crs'], f"importa GeoPDF como fundo georreferenciado ({ok['code']}, {ok['w']:.0f} m de largura)")
        below = await pg.evaluate("(()=>{ const R=S.layers.filter(L=>L.type==='raster').pop(); return S.layers.filter(L=>L.type==='vector').every(V=>V.olLayer.getZIndex()>R.olLayer.getZIndex()); })()")
        check(below, 'GeoPDF importado fica abaixo das camadas de desenho')

        # celular (tela de toque): barra de edição substitui atalhos de teclado
        tctx = await b.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
        await tctx.route('**/*', route); tp = await tctx.new_page(); await tp.goto(url); await tp.wait_for_timeout(2500)
        await tp.evaluate("selectFeature(S.layers.flatMap(L=>L.type==='vector'?L.source.getFeatures():[]).find(f=>f.getGeometry().getType()==='Polygon'))")
        await tp.click('[data-eb=vertices]'); await tp.click('[data-eb=delvtx]')
        n0 = await tp.evaluate('selFeature().getGeometry().getCoordinates()[0].length')
        xy = await tp.evaluate("(()=>{const r=$('#map').getBoundingClientRect(),p=map.getPixelFromCoordinate(selFeature().getGeometry().getCoordinates()[0][1]);return [r.left+p[0],r.top+p[1]];})()")
        await tp.touchscreen.tap(xy[0], xy[1]); await tp.wait_for_timeout(600)
        n1 = await tp.evaluate('selFeature().getGeometry().getCoordinates()[0].length')
        hint = await tp.evaluate("$('#hint').textContent")
        check(n1 == n0 - 1 and 'Alt' not in hint, f'toque: remover vértice pela barra de edição ({n0 - 1}→{n1 - 1} vértices), dica sem atalhos de teclado')
        await tctx.close()

        # GPS simulado: coleta por vértice
        await pg.evaluate('gpsOpen()'); await pg.wait_for_timeout(800)
        await pg.click('[data-gp=start]')
        base = (-13.497, -48.302); d = 0.0009  # ~100 m
        for lat, lon in [(0, 0), (0, d), (-d, d), (-d, 0)]:
            await ctx.set_geolocation({'latitude': base[0] + lat, 'longitude': base[1] + lon, 'accuracy': 4})
            await pg.evaluate('gpsCollectVertex()'); await pg.wait_for_timeout(200)
            for _ in range(3):
                await ctx.set_geolocation({'latitude': base[0] + lat + 1e-6, 'longitude': base[1] + lon, 'accuracy': 4}); await pg.wait_for_timeout(150)
                await ctx.set_geolocation({'latitude': base[0] + lat, 'longitude': base[1] + lon, 'accuracy': 4}); await pg.wait_for_timeout(150)
            await pg.evaluate('gpsUseNow()')
        st = await pg.evaluate('gpsStats()')
        check(st['n'] == 4 and 8000 < st['area'] < 11000, f"GPS por vértice: {st['n']} vértices, área {st['area']:.0f} m²")
        if SHOTS: await pg.screenshot(path=str(OUT / 'gps_vertices.png'))
        await pg.click('[data-gp=finish]'); await pg.wait_for_timeout(300); await pg.click('.modal .foot .primary'); await pg.wait_for_timeout(300)
        check(await pg.evaluate('S.layers.some(L=>L.name==="Caminhamento GPS"&&L.source.getFeatures().length===1)'), 'GPS salva polígono em camada')

        # GPS simulado: contínuo, linha
        await pg.evaluate('gpsOpen()'); await pg.wait_for_timeout(300)
        await pg.click('#gpMode [data-v=continuo]'); await pg.click('#gpGeom [data-v=linha]'); await pg.click('[data-gp=start]')
        for i in range(12):
            await ctx.set_geolocation({'latitude': base[0], 'longitude': base[1] + i * 0.00005, 'accuracy': 25 if i == 5 else 4}); await pg.wait_for_timeout(180)
        st = await pg.evaluate('gpsStats()')
        check(st['n'] == 11 and 55 < st['d'] < 65, f"GPS contínuo: {st['n']} pontos (1 imprecisa descartada), {st['d']:.1f} m")
        await pg.evaluate('GPS.session=null; gpsSave(); trackSource.clear(); gpsClose()')
        # GPS contínuo sem leituras boas por mais de 20 s: aceita leitura um pouco pior, sem deixar buraco na trilha
        r = await pg.evaluate('''(()=>{ GPS.session=Object.assign({},GPS_DEF,{id:'t',mode:'continuo',geom:'linha',started:0,pts:[],paused:false,rej:0});
            const at=(t,acc,dx)=>gpsOnPos({coords:{longitude:-48.302+dx,latitude:-13.497,accuracy:acc},timestamp:t});
            at(1000,18,0); at(25000,18,0.0001); at(26000,18,0.0002); at(27000,6,0.0003);
            const o={n:GPS.session.pts.length,rej:GPS.session.rej}; GPS.session=null; gpsSave(); trackSource.clear(); return o; })()''')
        check(r['n'] == 2 and r['rej'] == 2, f"GPS contínuo: tolera sinal fraco após 20 s ({r['n']} pontos, {r['rej']} descartadas)")

        # projetos salvos no aparelho (IndexedDB) e imagem raster persistida
        await pg.evaluate("""async()=>{ const c=document.createElement('canvas'); c.width=c.height=64; const x=c.getContext('2d'); x.fillStyle='#c00'; x.fillRect(0,0,64,64);
            const ctr=map.getView().getCenter(); addRaster('teste.png', await canvasBlob(c), [ctr[0]-200,ctr[1]-200,ctr[0]+200,ctr[1]+200], S.crs); await persistProject(); }""")
        first = await pg.evaluate('S.projId')
        await pg.evaluate("ACTIONS.novo()"); await pg.fill('#npName', 'Projeto B'); await pg.locator('.modal-bg').last.locator('.foot .primary').click(); await pg.wait_for_timeout(2500)
        n = await pg.evaluate("async()=>(await dbAll('projetos')).length")
        check(n >= 2 and await pg.evaluate('S.projName') == 'Projeto B', f'novo projeto criado sem perder o anterior ({n} projetos)')
        await pg.reload(); await pg.wait_for_timeout(2500)
        check(await pg.evaluate('S.projName') == 'Projeto B', 'reabre o último projeto ao recarregar')
        await pg.evaluate(f"async()=>{{ await openRecord(await dbGet('projetos','{first}')); }}"); await pg.wait_for_timeout(600)
        check(await pg.evaluate("S.layers.some(L=>L.type==='raster'&&L.name==='teste.png') && S.layers.some(L=>L.style&&L.style.symMode==='categorizado')"), 'projeto anterior reaberto com imagem e simbologia')
        await pg.evaluate('openProjects()'); await pg.wait_for_timeout(500)
        check(await pg.evaluate("document.querySelectorAll('.prjlist li[data-id]').length") >= 2, 'janela Meus projetos lista os projetos')
        if SHOTS: await pg.screenshot(path=str(OUT / 'projetos.png'))
        await pg.keyboard.press('Escape')

        # abertura offline
        await pg.wait_for_timeout(1500); await ctx.set_offline(True); await pg.reload(); await pg.wait_for_timeout(2500)
        check(await pg.evaluate('typeof ol==="object" && S.layers.length>0'), 'abre offline pelo cache do app')
        if SHOTS: await pg.screenshot(path=str(OUT / 'offline.png'))
        check(not errs, 'sem erros de JavaScript' + (f': {errs[:3]}' if errs else ''))
        await b.close()
    srv.shutdown(); print('\n' + ('TUDO OK' if not fails else f'{len(fails)} FALHA(S)')); sys.exit(1 if fails else 0)

asyncio.run(main())
