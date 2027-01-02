# xpilot360-mcp

[English](README.md)

**Serveur MCP pour piloter et tester ses propres portages sur une vraie Xbox 360.** Un assistant envoie la version d'essai, la
lance, appuie sur la manette, voit l'image, mesure la vitesse, ferme le jeu et lit son journal. Utilisable aussi en ligne de commande.

> Les messages et les noms de l'outil sont en anglais.

> **Pas pour n'importe quel jeu** : seulement ceux que l'on compile soi-même avec [xSDK](https://github.com/xenosworks/xsdk).

## Serveur MCP

Une fois le jeu préparé (partie suivante), copier `examples/mcp.json` en `.mcp.json` à la racine du projet (hors de Git : il contient l'adresse de la console).

| Outil | Effet |
|---|---|
| `xbox_status` | ce qui tourne |
| `xbox_launch` | sauvegarde, envoi si le programme a changé, lancement ; reprend un essai déjà en marche |
| `xbox_upload` | envoie le programme et les données qui ont changé (`data` du `.toml`), sans lancer ; crée le dossier du jeu s'il manque |
| `xbox_press` | joue des appuis, rend l'image |
| `xbox_screenshot` | rend l'image |
| `xbox_until` | appuie jusqu'à voir un écran connu, rend l'image |
| `xbox_verify` | dit si c'est bien un écran connu, rend l'image |
| `xbox_measure` | images par seconde, et les saccades : l'image la plus longue, les images trop longues, et à quel moment ; la mémoire, et si elle monte régulièrement ; peut appuyer pendant ce temps |
| `xbox_close` | ferme le jeu, rend le journal, les plantages et le chemin du scénario enregistré |
| `xbox_log` | copie le journal sur le PC même sans séance, une fois le jeu fermé (avant, la console peut le refuser) ; rend la fin, ou les lignes qui contiennent un texte |
| `xbox_run_scenario` | un essai entier, répétable |

L'assistant ne peut lancer que les jeux nommés dans le réglage : il ne choisit ni chemin, ni fichier, ni adresse mémoire.

`xbox_until` et `xbox_verify` servent pendant une séance, et seulement avec les écrans déclarés en `[landmark.…]` dans le `.toml`
du jeu (leur description les liste). Ils font comme les ordres `until` et `verify` des scénarios ; pour `xbox_verify`, un écran
différent est une réponse et non une erreur, et `xbox_until` rend la dernière image quand il abandonne.

Arguments : `screen` est le nom du repère ; `xbox_until` demande aussi `buttons` (une série d'appuis, par exemple `a:120`) et
`most` (nombre maximal de séries, de 0 à 99). `xbox_measure` accepte `buttons` : des
appuis à jouer dès le début de la mesure. `xbox_press`, `xbox_until` et `xbox_measure` acceptent `pad`, la manette qui appuie :
1 (par défaut) ou 2.

## Manette 2

`pad=2` dans `xbox_press`, `xbox_until` et `xbox_measure`, ou `pad2` avant les appuis dans un scénario (`press pad2 start:120`), appuie sur la
manette 2, par exemple pour rejoindre une partie à deux. Sinon, c'est la manette 1.

- **Une seule manette est simulée à la fois.** Appuyer sur l'une débranche l'autre, sauf si une vraie manette est allumée : le jeu
  peut se mettre en pause. L'outil le dit à chaque changement, mais ne peut pas savoir si une vraie manette est là. Pour passer
  librement de l'une à l'autre, laisser deux vraies manettes allumées, sans y toucher.
- **Un jeu qui ne lit pas la manette 2** ne joue jamais l'appui : l'outil le refuse après environ 5 s, l'abandonne, et la manette 1
  remarche. Dans un scénario, c'est un échec.
- **Appuyer sur les deux en même temps n'est pas possible**, ni garder les deux simulées : il faudrait changer `game/`.

## Enregistrer une séance

Ce qui réussit pendant une séance (`xbox_press`, `xbox_screenshot`, `xbox_until`, `xbox_verify`, `xbox_measure`) est écrit en
scénario dans `results/<date>/scenario.txt`, à rejouer avec `xbox_run_scenario` ou `pc/xpilot.py run`. Le fichier est réécrit
après chaque ordre : il est là même si la console se tait ou si le serveur s'arrête ; `xbox_close` donne son chemin. Sans ordre
réussi, pas de fichier.

- **Attentes** : le temps réellement passé depuis le dernier ordre noté, réflexion de l'assistant comprise, coupé à 30 s (le temps
  réel est alors donné en remarque : remonter la valeur à la main si un chargement l'exige). Une attente demandée (`wait`) n'est
  jamais raccourcie. Un rejeu est donc plus lent que nécessaire, et ne risque d'aller trop vite qu'après un long silence dans la séance.
- L'image rendue par `xbox_press` devient `capture view`.
- Un ordre refusé n'est pas noté. Deux cas restent en remarque : un `xbox_until` qui a abandonné (ses appuis ne sont **pas**
  rejoués, le rejeu peut donc diverger) et un `xbox_verify` qui a répondu non.
- Un appui après lequel le jeu est trouvé fermé devient `press_last` ; si le journal montre un plantage, il passe en remarque. Un
  jeu fermé à la main juste après un appui est considéré comme fermé par cet appui.
- Une séance reprise sur un jeu déjà lancé le dit en tête : son scénario ne part pas du début.

## Temps de chaque image

`xbox_measure` et l'ordre `measure` donnent la moyenne, puis ce qu'une moyenne cache :

```
measure: 29.4 frames per second over 10 s
frames: usually 33.3 ms, longest 183.4 ms at 6.2 s
too long (over 41.7 ms): 3 of 294: 66.7 ms at 2.1 s, 183.4 ms at 6.2 s, 50.0 ms at 8.0 s
```

- **Ce qui est mesuré** : le temps entre deux fins d'image côté jeu (`xsdk_present_end`), **pas l'affichage sur la télé**. Une image
  finie attend le rafraîchissement de l'écran : une petite irrégularité peut donc ne pas se voir.
- **Trop long** (`too long`) : un demi-rafraîchissement d'un écran 60 Hz (8,3 ms) de plus que la durée habituelle, qui est la médiane
  de la mesure. Soit environ 25 ms à 60 images par seconde et 41,7 ms à 30. Un jeu lent tout le temps n'a pas de saccade : voir la moyenne.
- **Le moment** : en secondes depuis le début de la mesure, à une image près environ.
- **Mesurer un chargement** : `xbox_measure` avec `buttons` (`measure 20 a:120` dans un scénario) appuie une fois la mesure commencée.
  `xbox_press` suivi d'une mesure rate le chargement : il ne rend la main que quand le jeu a lu tout l'appui, et un jeu qui charge ne
  lit pas la manette. Les appuis ne doivent pas durer plus que la mesure. Si le jeu ne les a pas tous lus à la fin, l'outil le
  dit ; s'il n'a rien lu, l'ordre échoue, mais la mesure est gardée.
- **Une capture** arrête le jeu : l'image qui la suit est comptée à part, jamais comme saccade.
- **Jeu figé ou en chargement à la fin** : la dernière image n'est pas finie, l'outil estime depuis combien de temps elle dure.
- **Dans le jeu** : 256 Ko de mémoire, pour les 65536 dernières images (18 minutes à 60 par seconde). Rien n'est lu pendant la
  mesure ; à chaque image, ni journal, ni allocation, ni attente.
- **Un jeu d'essai d'avant la 4.5.0** marche encore, avec la moyenne seule et un message : le reconstruire pour avoir ces temps.

## Mémoire

`xbox_measure` et l'ordre `measure` donnent aussi la mémoire, pour repérer les fuites :

```
memory: malloc 41.2 MB at the start, 42.2 MB at the end, highest 44.0 MB at 12.0 s, +512 KB per minute
memory: free 380.1 MB at the start, 379.1 MB at the end, lowest 377.0 MB at 12.0 s, +512 KB per minute taken
memory: steady rise until the end: malloc 498 KB per minute, pages taken 505 KB per minute. Not a proof of a leak: a loading or a cache does it too, measure for longer
```

| | Compte | Ne compte pas |
|---|---|---|
| `malloc` (`mallinfo`) | les blocs pas encore libérés (`malloc`, `new`), petits et gros, avec ce que malloc ajoute lui-même | ce qui ne passe pas par malloc : textures et autre mémoire graphique (`xsdk_gpu_alloc`), piles des fils d'exécution, `mmap`, le programme et ses variables statiques |
| `free` (`MmQueryStatistics`) | les pages de 4 Ko que le noyau garde libres pour le jeu : textures, piles et programme sont tous dans ce qui est pris | ce qui se passe dans la mémoire déjà prise : un petit bloc libéré reste souvent au jeu, et une petite fuite peut remplir d'anciens trous avant de prendre une page |

- **Une fuite de textures** ne se voit que dans `free` ; une petite fuite de blocs se voit d'abord dans `malloc`.
- **Le tas n'est pas pris d'un bloc** : xSDK ne réserve au départ que des adresses, et prend les pages quand le tas grandit. Mais un
  jeu qui alloue un gros bloc et le partage lui-même cache ses fuites aux deux chiffres.
- **Par minute** (`per minute`) : du début à la fin, un seul chargement y compte donc. **Hausse régulière** (`steady rise`) : la
  mesure est coupée en six, et le plus bas de chaque partie dépasse celui de la partie d'avant ; son rythme ne compte pas la
  première partie, et moins de 16 Ko après elle n'est pas signalé. Il faut 30 s ou plus. Une mémoire qui monte puis reste stable n'est pas signalée, ni une fuite par rares
  paliers, par exemple une à chaque chargement : pour celle-là, revenir au même endroit après chaque chargement, mesurer, et comparer les fins.
- **Le moment** : le jeu regarde environ une fois par seconde, à la fin d'une image, jamais à chaque image, car `mallinfo` garde
  le verrou de malloc pendant qu'il parcourt les blocs libres. Le début est la dernière lecture avant la mesure. Un pic entre deux
  lectures, ou pendant un chargement qui n'affiche rien, n'est pas vu. `slowest_read_ms`, dans le rapport, dit ce que la lecture la plus lente a coûté au jeu.
- **La première capture** prend 3,6 Mo, gardés jusqu'à la fin du jeu : en faire une avant de mesurer, pas pendant.
- **Dans le jeu** : 20 Ko de plus, pour les 1024 dernières lectures (17 minutes).
- **Un jeu d'essai d'avant la 4.7.0** marche encore, avec un message qui dit que la mémoire n'est pas disponible : **reconstruire le jeu de test** pour l'avoir.

## Le rapport

`results/<date>/report.json` dit ce qui s'est passé. Pour pouvoir comparer deux essais plus tard, il garde aussi :

- `program` : l'empreinte du programme d'essai, la même que dans `uploads.json`. Absente quand une séance reprend un jeu déjà
  lancé : rien ne dit quelle version tourne.
- `scenario` : le chemin de `scenario.txt`, le scénario joué, ou celui enregistré pendant la séance.
- `measure_seconds` : la durée demandée pour chacune des mesures (`measures`), dans le même ordre.
- `measure_frames` (depuis la 4.5.0) : le temps des images pour chacune des mesures (`measures`), dans le même ordre, ou `null` si le
  jeu d'essai ne le donne pas. `worst` liste les 10 plus longues des images trop longues (`too_long`), dans l'ordre du temps.
  `longest_ms` et `too_long` ne comptent ni les images de `after_capture`, ni celle qui n'était pas finie (`frozen_at_end_s`).
- `measure_memory` (depuis la 4.7.0) : la mémoire pendant chacune des mesures (`measures`), dans le même ordre, ou `null` si le jeu
  d'essai ne la donne pas. Tailles en Ko. `steady_per_minute_kb` vaut 0 sans hausse régulière, et `null` si la mesure est trop courte pour le dire.

Les rapports d'avant la 4.3.0 n'ont pas tout cela. Rien ne compare encore deux essais.

## Ajouter à un portage

1. Dans son `CMakeLists.txt`, après la cible, puis construire dans un autre dossier avec `-DXPILOT_DIR=<ce dossier>` :

   ```cmake
   if(XPILOT_DIR)
     include(${XPILOT_DIR}/game/xpilot.cmake)
     xpilot_add(default)
   endif()
   ```

   Sans `XPILOT_DIR`, rien n'est ajouté. **Ne jamais publier une version d'essai** : tout PC du réseau peut la piloter.
2. Copier `examples/game.toml` dans le projet et le remplir.
3. Régler le serveur MCP (partie précédente), ou passer par la ligne de commande.

## Ligne de commande

Le même code, sans assistant, par exemple pour rejouer un scénario :

```sh
XBOX_HOST=<adresse> pc/xpilot.py status
XBOX_HOST=<adresse> pc/xpilot.py run mongame.toml menu.txt
XBOX_HOST=<adresse> pc/xpilot.py upload mongame.toml
XBOX_HOST=<adresse> pc/xpilot.py log mongame.toml
```

`status` dit ce qui tourne, `run` joue un scénario entier, `upload` envoie sans lancer, `log` copie et affiche le journal.

`pc/pad.py` décrit les touches, `ORDERS` dans `pc/session.py` les ordres. Images, sauvegardes, journal et rapport :
`results/<date>/` à côté du `.toml`.

Un appui s'écrit `<touches jointes par +>:<millisecondes>`. Touches : `a b x y lb rb start back l3 r3 up down left right`, et
`none` (rien d'appuyé). Gâchettes : `lt=` `rt=` (0 à 255). Sticks : `lx=` `ly=` `rx=` `ry=` (-32768 à 32767).

Ordres d'un scénario, un par ligne (`#` commence une remarque), comme dans `examples/menu.txt` :

| Ordre | Effet |
|---|---|
| `wait 20` | attend 20 secondes |
| `press right:120 none:300 a:120` | appuie |
| `press pad2 start:120` | pareil sur la manette 2 ; `pad2` se met aussi avant les appuis de `until`, `measure` et `press_last` |
| `capture menu` | prend une image nommée `menu` |
| `measure 10` | mesure les images par seconde, le temps de chaque image et la mémoire pendant 10 secondes |
| `measure 20 a:120` | pareil pendant 20 secondes, en appuyant une fois la mesure commencée |
| `until menu 6 a:120` | appuie jusqu'à l'écran `[landmark.menu]` du `.toml`, 6 fois au plus |
| `verify menu` | échec si ce n'est pas cet écran |
| `press_last a:120` | cet appui doit fermer le jeu |

Un repère (`landmark`) est un écran à reconnaître, par une zone qui n'y change jamais.

## Contenu

| Dossier | Rôle |
|---|---|
| `game/` | deux fichiers C ajoutés à la version d'essai (`--wrap`) : aucune ligne du jeu à changer |
| `pc/` | le serveur MCP et la ligne de commande, reliés à la console par XBDM (port 730) |
| `tests/run.sh` | tout sur le PC : le code du jeu en PowerPC sous `qemu`, devant une fausse console (environ 90 s ; à lancer seul, il dépend du temps) |
| `examples/` | fiche d'un jeu, scénario, réglage du serveur MCP |

Il faut : une console qui exécute du code non signé, avec le greffon Xbdm et Aurora ou Omni360 ; un jeu fait avec xSDK, qui lit la
manette par `XamInputGetState` et affiche en 1280x720 par `xsdk_present` (vulkan4xenon le fait) ; sur le PC, Linux, Python 3.11
et Pillow. Pour les tests : `qemu-ppc` et `powerpc-linux-gnu-gcc`.

## Prudences

- Une connexion à la fois, même entre deux programmes ; rien ne reste ouvert entre deux demandes.
- Au premier silence de la console, tout s'arrête jusqu'à ce qu'un humain ait regardé l'écran.
- N'efface rien, ne touche jamais `default.xex`, garde sur le PC (`replaced/`) tout fichier remplacé qu'il n'avait pas envoyé, ne démarre jamais par-dessus un autre jeu.
- « PASSED » (réussi) veut dire « pas d'erreur » : regarder les images. Elles montrent ce que le jeu a calculé, ni la sortie HDMI ni le son.
- Une capture arrête le jeu environ 0,2 s.

## État

Version 4.0.0 essayée le 31/12/2026 sur une console (Jasper, noyau 17559) avec un jeu (Driver), par le serveur MCP :
`xbox_status`, `xbox_upload` (le programme seul), un scénario entier, une séance (lancement, appuis, capture, mesure, fermeture)
et `xbox_log` avec une recherche, après la fermeture. Retour au tableau de bord Omni360, aucun plantage.

Pas encore essayé sur console : l'envoi des données d'un jeu (`data` dans le `.toml`), Aurora comme point de départ, et l'arrêt sur silence pendant un essai (vu seulement avec une console injoignable avant le lancement).
Essayés le 02/01/2027 avec Driver : le programme PC lancé à la main (`run`), et les gâchettes en jeu (la voiture accélère, puis freine).
`xbox_log` pendant que Driver tourne : la console le refuse (`414- access denied`), la séance continue ; le journal se lit après la fermeture.

La version 4.1.0 ajoute `xbox_until` et `xbox_verify`. `xbox_until` essayé les 01 et 02/01/2027 sur une vraie console avec Driver,
`xbox_verify` le 02/01 : un oui et un non, justes tous les deux.

La version 4.2.0 enregistre une séance en scénario. Essayée le 01/01/2027 sur une vraie console avec Driver : une séance a été
enregistrée (`xbox_close` a donné le fichier) et ce fichier a été rejoué. Le 02/01, un appui qui a fermé le jeu a été noté
`press_last` : l'outil dit d'abord que le jeu ne répond plus, puis `xbox_status` ou `xbox_close` le voit fermé. Ce fichier n'a pas été rejoué. Les autres cas (ordre refusé, séance reprise, silence, plantage) n'ont été essayés qu'avec la fausse console.

La version 4.3.0 ajoute au rapport le programme, le scénario et les durées. Essayée les 01 et 02/01/2027 sur
une vraie console avec Driver, en séance et en scénario.

La version 4.4.0 ajoute la manette 2. Essayée le 01/01/2027 sur une vraie console avec Driver et deux vraies manettes allumées : les
manettes 2, 1 et 2, tour à tour, ont déplacé le menu, aucune n'a été vue débranchée, et la séance enregistrée a été rejouée avec les mêmes images.
**Pas encore essayé sur console** : sans vraie manette, un jeu qui ne lit pas la manette 2, une partie à deux.
`press_last pad2` essayé le 02/01/2027 : la manette 2 a fermé le jeu depuis son menu.

La version 4.5.0 ajoute le temps de chaque image. Essayée les 01 et 02/01/2027 sur une vraie console avec Driver : au menu, en conduite
(60 s), pendant un chargement (75 s) et pendant 10 minutes. **Pas encore essayé sur console** : un jeu figé à la fin de la mesure. `game/` a changé : **reconstruire le jeu d'essai** pour avoir ces temps.

La version 4.6.0 ajoute les appuis pendant une mesure. Essayée le 02/01/2027 sur une vraie console avec Driver : une ville choisie avec
`buttons`, son chargement (environ 4 s) vu dès le début d'une mesure de 20 s ; puis dans un scénario, avec `pad2`, et avec des appuis pas finis à la fin.
**Pas encore essayé sur console** : des appuis pas lus du tout. `game/` n'a pas changé : rien à reconstruire. `xbox_measure` n'est plus déclaré en lecture seule : un assistant peut demander avant de l'utiliser.

La version 4.7.0 ajoute la mémoire. Essayée le 02/01/2027 sur une vraie console avec Driver : 30 s au menu, 60 s de conduite, trois
chargements de suite de la même ville, 60 s sans bouger ; une lecture a coûté au jeu 0,04 ms au plus. **Pas encore essayé sur console** : une vraie
fuite, une mesure de plusieurs minutes, un jeu d'avant la 4.7.0. `game/` a changé : **reconstruire le jeu de test** pour l'avoir.

## Venir de la version 3

Arguments, ordres, touches, commandes, dossiers et fichiers ont maintenant des noms anglais. Dans un portage : inclure
`game/xpilot.cmake` et appeler `xpilot_add` ; dans le `.toml`, `[repere.…]` devient `[landmark.…]` ; réécrire les scénarios ;
renommer `envois.json` en `uploads.json`.

## Sources et licence

L'idée d'un serveur MCP pour voir et piloter la console vient de
[xbox360-dev-loop](https://github.com/brooklynDev/xbox360-dev-loop) (MIT) ; aucun code repris.

MIT, voir `LICENSE`. Projet indépendant, sans lien avec Microsoft. Écrit avec l'aide de Claude (Anthropic).
