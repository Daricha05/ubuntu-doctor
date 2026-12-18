.PHONY: setup dev dev-browser test contracts deb deb-engine clean

setup:        ## Installe les dépendances de développement (Ubuntu)
	scripts/setup-dev.sh
dev:          ## Application desktop Tauri en développement
	scripts/dev.sh
dev-browser:  ## Moteur + interface dans le navigateur (sans Tauri)
	scripts/dev-browser.sh
test:         ## Tests backend + frontend
	scripts/test.sh
contracts:    ## Régénère shared/api-contracts
	scripts/export-contracts.sh
deb:          ## Paquet .deb complet (Ubuntu 24.04 : PYVER=3.12 ; 22.04 : PYVER=3.10)
	packaging/build-deb.sh
deb-engine:   ## Paquet .deb du moteur seul
	SKIP_DESKTOP=1 packaging/build-deb.sh
clean:
	rm -rf dist apps/desktop/dist apps/desktop/src-tauri/target backend/.pytest_cache
