# Interface de déploiement. Usage : make <cible>
# Prérequis : docker + docker compose, fichier .env (cf. .env.example).

.PHONY: help env refs up apache update logs status stats watch key keys key-revoke down test lint
.ONESHELL:

help:            ## liste des cibles
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | \
	  awk -F':.*## ' '{printf "  make %-10s %s\n", $$1, $$2}'

dev:
	.python_env/bin/uvicorn card_api.main:app --reload

env:             ## crée .env depuis l'exemple (à éditer ensuite)
	@test -f .env || (cp .env.example .env \
	  && sed -i "s/changez-moi/$$(openssl rand -hex 16)/" .env \
	  && echo ".env créé (sel généré), éditer DOMAIN puis: make up")

# `main` est une cible MOUVANTE, et Docker met une couche en cache
# d'après le TEXTE de son instruction : `pip install .../main.tar.gz` ne
# change jamais, donc la couche n'est jamais refaite et card reste à la
# révision du tout premier build. Constaté le 2026-08-04, la prod servait
# un corpus vieux de deux semaines en annonçant honnêtement son commit.
#
# On résout donc `main` en son commit ICI. L'ARG change dès que le dépôt
# bouge, la couche s'invalide d'elle-même, et `build_refs.json` devient
# vrai par construction puisque la ref installée EST le commit. Aucun
# CARD_REF nomme une REF, jamais une version installée : `main`, un tag
# ou un SHA. On la RÉSOUT toujours, sauf si c'est déjà un SHA de 40
# caractères. Poser `CARD_REF=main` dans .env ne fige donc rien, c'est le
# défaut ; pour figer vraiment, on y met un SHA ou un tag.
refs:
	@set -e
	resoudre() {
	  depot=$$1; ref=$$2
	  case "$$ref" in
	    *[!0-9a-f]* | "" ) ;;
	    ????????????????????????????????????????) echo "$$ref"; return ;;
	  esac
	  sha=$$(git ls-remote "https://github.com/lou-heraut/$$depot" "$$ref" \
	         | grep -E "refs/(heads|tags)/$$ref(\^\{\})?$$" | tail -1 | cut -f1)
	  test -n "$$sha" || { echo "ref '$$ref' introuvable dans $$depot" >&2; exit 1; }
	  echo "$$sha"
	}
	CARD_REF=$${CARD_REF:-$$(sed -n 's/^CARD_REF=//p' .env 2>/dev/null || true)}
	STASE_REF=$${STASE_REF:-$$(sed -n 's/^STASE_REF=//p' .env 2>/dev/null || true)}
	CARD_REF=$${CARD_REF:-main}; STASE_REF=$${STASE_REF:-main}
	CARD_SHA=$$(resoudre card $$CARD_REF) || exit 1
	STASE_SHA=$$(resoudre stase $$STASE_REF) || exit 1
	test -n "$$CARD_SHA" -a -n "$$STASE_SHA" || exit 1
	echo "card  $$CARD_REF -> $$CARD_SHA"
	echo "stase $$STASE_REF -> $$STASE_SHA"
	# Le commit de card-api n'est publié que si ce qui entre dans l'image
	# est exactement ce commit : une modification locale le ferait mentir.
	API_COMMIT=""
	if test -z "$$(git status --porcelain -- pyproject.toml README.md src scripts)"; then
	  API_COMMIT=$$(git rev-parse HEAD 2>/dev/null || true)
	fi
	echo "card-api -> $${API_COMMIT:-arbre modifié, commit non publié}"
	CARD_REF=$$CARD_SHA; STASE_REF=$$STASE_SHA
	export CARD_REF STASE_REF API_COMMIT
	docker compose up -d --build

up: env          ## construit et lance (première fois ou après modif locale)
	@$(MAKE) --no-print-directory refs

apache:          ## génère et active le vhost Apache (DOMAIN lu dans .env)
	@set -e
	test -f .env || { echo "pas de .env : make env, puis éditer DOMAIN"; exit 1; }
	DOMAIN=$$(sed -n 's/^DOMAIN=//p' .env)
	test -n "$$DOMAIN" || { echo "DOMAIN manquant dans .env"; exit 1; }
	PORT=$$(sed -n 's/^CARD_API_PORT=//p' .env); PORT=$${PORT:-8000}
	printf '%s\n' \
	  "# Généré par « make apache » (card-api) ; DOMAIN vient de .env." \
	  "<VirtualHost *:80>" \
	  "    ServerName $$DOMAIN" \
	  "    ProxyPreserveHost On" \
	  "    ProxyPass        / http://127.0.0.1:$$PORT/" \
	  "    ProxyPassReverse / http://127.0.0.1:$$PORT/" \
	  "</VirtualHost>" \
	  | sudo tee /etc/apache2/sites-available/card-api.conf >/dev/null
	sudo a2enmod -q proxy proxy_http
	sudo a2ensite -q card-api
	sudo apachectl configtest
	sudo systemctl reload apache2
	echo "vhost actif : http://$$DOMAIN/"
	case "$$DOMAIN" in
	  *[a-zA-Z]*) echo "HTTPS : sudo certbot --apache -d $$DOMAIN" ;;
	  *) echo "HTTPS impossible sur une IP nue ; il faudra un nom de domaine." ;;
	esac

update:          ## met à jour le code et redéploie
	git pull --ff-only
	@$(MAKE) --no-print-directory refs
	@$(MAKE) --no-print-directory status

logs:            ## suit les logs de l'API
	docker compose logs -f api

status:          ## état des conteneurs + sonde de vie
	@docker compose ps
	@for i in 1 2 3 4 5 6 7 8 9 10; do \
	  docker compose exec -T api python -c "import urllib.request; \
	    print(urllib.request.urlopen('http://localhost:8000/v1/health').read().decode())" \
	    2>/dev/null && exit 0; \
	  sleep 1; \
	done; echo "API injoignable après 10 s"; exit 1

stats:           ## tableau de bord (usage, file de calcul, disque)
	@docker compose exec api python -m card_api.stats

watch:           ## tableau de bord rafraîchi en continu (Ctrl-C pour sortir)
	@docker compose exec api python -m card_api.stats --watch

key:             ## crée une clé de priorité : make key name="Prénom Nom, labo"
	@docker compose exec api python -m card_api.keys add "$(name)"

keys:            ## liste les clés de priorité
	@docker compose exec api python -m card_api.keys list

key-revoke:      ## révoque une clé : make key-revoke key=<jeton, préfixe ou nom>
	@docker compose exec api python -m card_api.keys revoke "$(key)"

down:            ## arrête le service
	docker compose down

test:            ## suite de tests (dev, hors Docker)
	.python_env/bin/python -m pytest -q

# Passe par le ruff de .python_env, jamais par celui du PATH : la version
# est épinglée dans pyproject.toml ([dev]) et le jeu de règles y est
# déclaré, donc ce verdict est celui de tout le monde. Un `ruff` attrapé
# ailleurs sur la machine ne le serait pas.
lint:            ## lint (ruff, version épinglée dans pyproject [dev])
	.python_env/bin/ruff check src tests scripts
