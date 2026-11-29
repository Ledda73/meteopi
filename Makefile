# MétéoPi — cibles de confort
.PHONY: install api web build test run kiosk doctor

install:            ## Installe toutes les dépendances (uv + pnpm)
	cd api && uv sync
	cd web && pnpm install

api:                ## API FastAPI avec rechargement à chaud (http://localhost:8000)
	cd api && uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

web:                ## Frontend Vite avec proxy vers l'API (http://localhost:5173)
	cd web && pnpm dev

build:              ## Compile le frontend dans web/dist
	cd web && pnpm build

test:               ## Tests backend
	cd api && uv run pytest -q

run: build          ## Build + serveur unique prod (API + dashboard sur :8000, local only)
	./scripts/run-api.sh

kiosk:              ## Installe le mode kiosque sur Raspberry Pi (sudo requis)
	sudo ./kiosk/install-kiosk.sh

doctor:             ## Pourquoi l'écran affiche une page d'erreur ? (lecture seule)
	./kiosk/doctor.sh
