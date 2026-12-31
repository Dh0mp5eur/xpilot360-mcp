# xpilot360-mcp

**Serveur MCP pour piloter et tester ses propres portages sur une vraie Xbox 360.** Un assistant envoie la version d'essai, la
lance, appuie sur la manette, voit l'image, mesure la vitesse, ferme le jeu et lit son journal. Utilisable aussi en ligne de commande.

**English:** an MCP server to drive and test your own [xSDK](https://github.com/xenosworks/xsdk) ports on a real Xbox 360: deploy,
launch, play controller input, see the picture, measure the frame rate, quit and fetch the log. Also a command-line tool. Two C
files are linked into a *test build* of the game; nothing is installed in the console's system. Documentation is in French.

> **Pas pour n'importe quel jeu** : seulement ceux que l'on compile soi-même avec xSDK.

## Serveur MCP

Une fois le jeu préparé (partie suivante), copier `exemples/mcp.json` en `.mcp.json` à la racine du projet (hors de Git : il contient l'adresse de la console).

| Outil | Effet |
|---|---|
| `xbox_status` | ce qui tourne |
| `xbox_launch` | sauvegarde, envoi si le programme a changé, lancement ; reprend un essai déjà en marche |
| `xbox_upload` | envoie le programme et les données qui ont changé (`data` du `.toml`), sans lancer ; crée le dossier du jeu s'il manque |
| `xbox_press` | joue des appuis, rend l'image |
| `xbox_screenshot` | rend l'image |
| `xbox_measure` | images par seconde |
| `xbox_close` | ferme le jeu, rend le journal et les plantages |
| `xbox_log` | copie le journal sur le PC à tout moment, même sans séance ; rend la fin, ou les lignes qui contiennent un texte |
| `xbox_run_scenario` | un essai entier, répétable |

L'assistant ne peut lancer que les jeux nommés dans le réglage : il ne choisit ni chemin, ni fichier, ni adresse mémoire.

## Ajouter à un portage

1. Dans son `CMakeLists.txt`, après la cible, puis construire dans un autre dossier avec `-DXPILOT_DIR=<ce dossier>` :

   ```cmake
   if(XPILOT_DIR)
     include(${XPILOT_DIR}/jeu/xpilot.cmake)
     xpilot_ajouter(default)
   endif()
   ```

   Sans `XPILOT_DIR`, rien n'est ajouté. **Ne jamais publier une version d'essai** : tout PC du réseau peut la piloter.
2. Copier `exemples/jeu.toml` dans le projet et le remplir.
3. Régler le serveur MCP (partie précédente), ou passer par la ligne de commande.

## Ligne de commande

Le même code, sans assistant, par exemple pour rejouer un scénario :

```sh
XBOX_HOST=<adresse> pc/xpilot.py etat
XBOX_HOST=<adresse> pc/xpilot.py essai monjeu.toml menu.txt
XBOX_HOST=<adresse> pc/xpilot.py upload monjeu.toml
XBOX_HOST=<adresse> pc/xpilot.py log monjeu.toml
```

`pc/manette.py` décrit les touches, `ORDERS` dans `pc/seance.py` les ordres. Images, sauvegardes, journal et rapport :
`resultats/<date>/` à côté du `.toml`.

## Contenu

| Dossier | Rôle |
|---|---|
| `jeu/` | deux fichiers C ajoutés à la version d'essai (`--wrap`) : aucune ligne du jeu à changer |
| `pc/` | le serveur MCP et la ligne de commande, reliés à la console par XBDM (port 730) |
| `tests/run.sh` | tout sur le PC : le code du jeu en PowerPC sous `qemu`, devant une fausse console (30 s ; à lancer seul, il dépend du temps) |
| `exemples/` | fiche d'un jeu, scénario, réglage du serveur MCP |

Il faut : une console qui exécute du code non signé, avec le greffon Xbdm et Aurora ou Omni360 ; un jeu fait avec xSDK, qui lit la
manette par `XamInputGetState` et affiche en 1280x720 par `xsdk_present` (vulkan4xenon le fait) ; sur le PC, Linux, Python 3.11
et Pillow. Pour les tests : `qemu-ppc` et `powerpc-linux-gnu-gcc`.

## Prudences

- Une connexion à la fois, même entre deux programmes ; rien ne reste ouvert entre deux demandes.
- Au premier silence de la console, tout s'arrête jusqu'à ce qu'un humain ait regardé l'écran.
- N'efface rien, ne touche jamais `default.xex`, garde sur le PC (`remplaces/`) tout fichier remplacé qu'il n'avait pas envoyé, ne démarre jamais par-dessus un autre jeu.
- « REUSSI » veut dire « pas d'erreur » : regarder les images. Elles montrent ce que le jeu a calculé, ni la sortie HDMI ni le son.
- Une capture arrête le jeu environ 0,2 s.

## État

Essayé le 31/12/2026 sur une console (Jasper, noyau 17559) avec un jeu (Driver), par le serveur MCP : un scénario entier, puis
une séance (lancement, appuis, capture, mesure, fermeture avec journal). Retour au tableau de bord Omni360, aucun plantage.

Pas encore essayé sur console : `xbox_upload`, `xbox_log`, le programme PC lancé à la main, Aurora comme point de départ, l'effet des
gâchettes en jeu, et l'arrêt sur silence pendant un essai (vu seulement avec une console injoignable avant le lancement).

## Sources et licence

L'idée d'un serveur MCP pour voir et piloter la console vient de
[xbox360-dev-loop](https://github.com/brooklynDev/xbox360-dev-loop) (MIT) ; aucun code repris.

MIT, voir `LICENSE`. Projet indépendant, sans lien avec Microsoft. Écrit avec l'aide de Claude (Anthropic).
