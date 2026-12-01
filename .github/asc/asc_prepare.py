"""Prepare one App Store version (never submits for review). Env: BUNDLE, VER, STEP=prepare|status.
prepare: reuse the open iOS version or create VER, set What's New (per locale) + marketing URL,
wait for the newest VALID build of VER, attach it, mark export compliance (no non-exempt encryption)."""
import json, os, time, urllib.request, urllib.error
import jwt
KEY_ID, ISSUER, P8 = os.environ['ASC_KEY_ID'], os.environ['ASC_ISSUER_ID'], os.environ['ASC_KEY_P8']
BUNDLE, VER, STEP = os.environ['BUNDLE'], os.environ['VER'], os.environ.get('STEP', 'status')
MARKETING = 'https://halfgridgames-ai.github.io'
EN = ("NEW: Name Race! Type up to 8 names, ask a question, and let the marbles decide 🎉\n"
      "NEW: Back a marble: pick one, watch the race, win coins\n"
      "Share your finish as a video clip in one tap\n"
      "Challenge friends to beat your Daily Race time with a link\n"
      "Invite friends to online rooms with a link\n"
      "Photo finishes, a rare giant beach ball, and phone buzz on big hits\n"
      "New marble trails in the shop")
PT = ("NOVO: Corrida de Nomes! Digite até 8 nomes, faça uma pergunta e deixe as bolinhas decidirem 🎉\n"
      "NOVO: Aposte numa bolinha: escolha uma, assista à corrida e ganhe moedas\n"
      "Compartilhe sua chegada como vídeo com um toque\n"
      "Desafie amigos a bater seu tempo na Corrida Diária com um link\n"
      "Convide amigos para salas online com um link\n"
      "Photo finish, uma bola de praia gigante rara e vibração nas grandes batidas\n"
      "Novos rastros de bolinhas na loja")
ES = ("NUEVO: ¡Carrera de Nombres! Escribe hasta 8 nombres, haz una pregunta y deja que las canicas decidan 🎉\n"
      "NUEVO: Apuesta por una canica: elige una, mira la carrera y gana monedas\n"
      "Comparte tu llegada como video con un toque\n"
      "Reta a tus amigos a superar tu tiempo en la Carrera Diaria con un enlace\n"
      "Invita a amigos a salas online con un enlace\n"
      "Fotofinish, una pelota de playa gigante poco común y vibración en los grandes choques\n"
      "Nuevas estelas de canicas en la tienda")
NOTES = lambda loc: PT if loc.startswith('pt') else ES if loc.startswith('es') else EN
EDITABLE = {'PREPARE_FOR_SUBMISSION', 'DEVELOPER_REJECTED', 'REJECTED', 'METADATA_REJECTED', 'INVALID_BINARY'}
def api(method, path, body=None):
    now = int(time.time())
    t = jwt.encode({'iss': ISSUER, 'iat': now, 'exp': now + 1100, 'aud': 'appstoreconnect-v1'}, P8, algorithm='ES256', headers={'kid': KEY_ID, 'typ': 'JWT'})
    req = urllib.request.Request('https://api.appstoreconnect.apple.com' + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Authorization': 'Bearer ' + t, 'Content-Type': 'application/json'})
    for k in range(4):
        try:
            with urllib.request.urlopen(req) as r:
                d = r.read(); return json.loads(d) if d else {}
        except urllib.error.HTTPError as e:
            msg = e.read().decode()[:1500]
            if e.code >= 500 and k < 3: time.sleep(10); continue
            print('  !', method, path.split('?')[0], e.code, msg); return None
app = api('GET', f'/v1/apps?filter[bundleId]={BUNDLE}')['data'][0]['id']
allv = api('GET', f'/v1/apps/{app}/appStoreVersions?filter[platform]=IOS&limit=6')['data']
for x in allv: print('version', x['attributes']['versionString'], x['attributes']['appStoreState'])
for b in api('GET', f'/v1/builds?filter[app]={app}&sort=-uploadedDate&limit=4')['data']:
    print('build', b['attributes']['version'], b['attributes']['processingState'], b['attributes']['uploadedDate'][:16])
if STEP != 'prepare': raise SystemExit(0)
problems = 0
v = next((x for x in allv if x['attributes']['appStoreState'] in EDITABLE), None)
if v and v['attributes']['versionString'] != VER:
    r = api('PATCH', f"/v1/appStoreVersions/{v['id']}", {'data': {'type': 'appStoreVersions', 'id': v['id'], 'attributes': {'versionString': VER}}})
    print('renamed open version', v['attributes']['versionString'], '->', VER, 'ok' if r else 'FAILED')
if not v:
    r = api('POST', '/v1/appStoreVersions', {'data': {'type': 'appStoreVersions', 'attributes': {'platform': 'IOS', 'versionString': VER, 'releaseType': 'AFTER_APPROVAL'},
             'relationships': {'app': {'data': {'type': 'apps', 'id': app}}}}})
    if not r: raise SystemExit('could not create version')
    v = r['data']; print('created version', VER)
for l in api('GET', f"/v1/appStoreVersions/{v['id']}/appStoreVersionLocalizations")['data']:
    loc = l['attributes']['locale']
    r = api('PATCH', f"/v1/appStoreVersionLocalizations/{l['id']}", {'data': {'type': 'appStoreVersionLocalizations', 'id': l['id'],
             'attributes': {'marketingUrl': MARKETING, 'whatsNew': NOTES(loc)}}})
    print('  whatsNew', loc, 'ok' if r else 'FAILED'); problems += 0 if r else 1
b = None
for k in range(60):
    bs = api('GET', f'/v1/builds?filter[app]={app}&filter[preReleaseVersion.version]={VER}&filter[processingState]=VALID&sort=-uploadedDate&limit=1')['data']
    if bs: b = bs[0]; break
    print('  waiting for a VALID', VER, 'build...'); time.sleep(30)
if not b: print('no VALID build yet'); raise SystemExit(1)
if b['attributes'].get('usesNonExemptEncryption') is None:
    api('PATCH', f"/v1/builds/{b['id']}", {'data': {'type': 'builds', 'id': b['id'], 'attributes': {'usesNonExemptEncryption': False}}})
r = api('PATCH', f"/v1/appStoreVersions/{v['id']}/relationships/build", {'data': {'type': 'builds', 'id': b['id']}})
print('attached build', b['attributes']['version'], 'ok' if r is not None else 'FAILED'); problems += 0 if r is not None else 1
v2 = api('GET', f"/v1/appStoreVersions/{v['id']}")['data']['attributes']
print(f"\nRESULT {VER} state {v2['appStoreState']} build {b['attributes']['version']} problems {problems}. Nothing was submitted for review.")
