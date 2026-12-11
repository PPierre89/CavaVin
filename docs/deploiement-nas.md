# Déploiement sur NAS derrière Nginx Proxy Manager

Profil visé : un NAS qui fait tourner Docker (UGREEN UGOS, Synology, Unraid…), un
[Nginx Proxy Manager](https://nginxproxymanager.com/) (NPM) sur le même hôte qui termine le
TLS (Let's Encrypt), un nom de domaine dynamique (DuckDNS…) et un routeur qui redirige
80/443 vers le NAS. Les noms ci-dessous (`cave.mondomaine.duckdns.org`, `192.168.1.0/24`)
sont des exemples à remplacer.

## 1. Le conteneur : sur le réseau de NPM, sans port publié

Tout le trafic passe alors par NPM : c'est ce qui rend `DJANGO_NUM_PROXIES=1` exact pour
*chaque* requête (l'IP vue par les limites anti-abus est celle que NPM a constatée, pas un
en-tête choisi par le client).

```bash
docker network create proxy            # une seule fois
docker network connect proxy <conteneur-npm>
```

Dans `docker-compose.yml` : supprimez le bloc `ports:` et décommentez les deux blocs
`networks` (le service, et `proxy: external: true` en bas du fichier). Dans `.env` :

```ini
DJANGO_ALLOWED_HOSTS=cave.mondomaine.duckdns.org
DJANGO_CSRF_TRUSTED_ORIGINS=https://cave.mondomaine.duckdns.org
DJANGO_TRUST_PROXY_SSL=True
DJANGO_NUM_PROXIES=1
PUID=1000        # `id <utilisateur>` en SSH : propriétaire du dossier data/
PGID=1000
CAVAVIN_SAUVEGARDE_HEURE=04:15
```

`ALLOWED_HOSTS` peut ne contenir que le domaine : la sonde de santé du conteneur
(`/api/sante/`) ne dépend pas du `Host`.

## 2. NPM : l'hôte proxy

**Details** — Domain : `cave.mondomaine.duckdns.org` · Scheme `http` · Forward Hostname
`cavavin` · Forward Port `8000` · **Block Common Exploits** : oui · **Cache Assets** : non
(il ignore les en-têtes de cache de l'app et n'apporte rien : les assets sont déjà servis
compressés et `immutable`) · Websockets : non.

**SSL** — certificat Let's Encrypt, **Force SSL** : oui (indispensable : sur le port 80, NPM
relaie tel quel un `X-Forwarded-Proto: https` fourni par le client), HTTP/2 : oui, HSTS : oui
une fois le HTTPS stable. Avec DuckDNS, un certificat *wildcard* `*.mondomaine.duckdns.org`
(challenge DNS, fournisseur DuckDNS, jeton du compte) sert tous les services ; demandez-le
seul, sans le domaine nu dans le même certificat (DuckDNS n'accepte qu'un enregistrement TXT
à la fois).

**Advanced** — à coller tel quel :

```nginx
# Délais alignés sur gunicorn (timeout 120 s) : une identification par photo peut
# dépasser les 90 s par défaut de NPM (504 côté navigateur alors que l'app termine).
proxy_read_timeout 125s;
proxy_send_timeout 125s;

# Admin Django, Swagger et schéma OpenAPI : réseau local uniquement.
location ~ ^/(admin|api/docs|api/schema)(/|$) {
    allow 10.0.0.0/8;
    allow 172.16.0.0/12;
    allow 192.168.0.0/16;
    deny all;
    include conf.d/include/proxy.conf;
}
```

Ne réduisez pas `client_max_body_size` (NPM accepte 2 Go par défaut) : le chargement d'un
catalogue depuis le panneau d'admin envoie un fichier de plusieurs centaines de Mo.

## 3. Accès depuis le réseau local par le même domaine

Sans réglage, un appareil du LAN qui résout le domaine obtient l'IP publique et dépend du
« NAT loopback » de la box, souvent absent en double NAT (box opérateur devant un routeur
personnel). Créez plutôt un enregistrement DNS local sur le routeur qui sert le DNS du LAN :
`cave.mondomaine.duckdns.org` → IP LAN du NAS. Sur une passerelle UniFi (Network 9.4) :
*Settings › Policy Table › Create New Policy › DNS*, type *Host (A)*. Le certificat reste
valide (même nom), et `/admin/` devient accessible depuis la maison.

## 4. Vérifications

Depuis un téléphone **en 4G/5G** (hors Wi-Fi) :

| Test | Attendu |
| --- | --- |
| `https://cave.mondomaine.duckdns.org/` | l'app |
| `https://cave.mondomaine.duckdns.org/admin/` | **403** |
| idem avec l'en-tête `X-Real-IP: 192.168.1.10` (curl) | **403** |
| `https://cave.mondomaine.duckdns.org/api/sante/` | `ok` |

Si `/admin/` répond depuis la 4G, NPM ne voit pas l'IP réelle des clients (Docker
« userland-proxy », ou un équipement qui réécrit la source) : la restriction LAN et les
limites anti-abus ne valent alors rien, corrigez avant d'exposer l'app. Dans les journaux de
NPM (`data/logs/proxy-host-*_access.log`), les accès 4G doivent montrer des IP publiques.

## 5. Sauvegardes

Avec `CAVAVIN_SAUVEGARDE_HEURE`, l'app écrit chaque jour un instantané cohérent et vérifié
dans `data/sauvegardes/` (`CAVAVIN_SAUVEGARDE_GARDER` conservés, 7 par défaut). C'est ce
dossier, plus `data/media/` (photos d'étiquette), que la sauvegarde du NAS doit emporter ;
`db.sqlite3` est en cours d'écriture et sa copie brute peut être incohérente.

Restauration : conteneur arrêté, remplacer `data/db.sqlite3` par l'instantané choisi (et
supprimer `db.sqlite3-wal` / `-shm` s'ils existent), redémarrer.

## Commandes ponctuelles

Lancez-les sous l'utilisateur de l'app, sinon les fichiers créés appartiennent à root
(réparé au redémarrage suivant, mais l'app peut entre-temps refuser d'écrire) :

```bash
docker compose exec -u cavavin app python manage.py sauvegarder
docker compose exec -u cavavin app python manage.py createsuperuser
```
