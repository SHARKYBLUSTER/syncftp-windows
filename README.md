# SyncFTP Windows Service

Application de synchronisation FTP/SFTP/FTPS pour Windows avec icône dans la zone de notification (system tray).

## Fonctionnalités

- **Icône system tray** : Accès rapide via clic droit dans la zone de notification Windows
- **Service en arrière-plan** : Synchronisation automatique selon planification
- **Multi-protocoles** : FTP, FTPS (SSL/TLS), SFTP (SSH)
- **Interface web locale** : Configuration facile via navigateur (http://127.0.0.1:8765)
- **Planification flexible** : Expressions cron pour automatiser les synchronisations
- **Sécurité** : Mots de passe chiffrés (AES-256 via Fernet)
- **Logs détaillés** : Historique complet des synchronisations
- **Base SQLite** : Stockage local léger et fiable

## Installation rapide

### Prérequis
- Windows 10/11
- Python 3.10 ou supérieur ([Télécharger](https://www.python.org/downloads/))
  - ⚠️ Cocher "Add Python to PATH" lors de l'installation

### Étapes

1. **Installer les dépendances**
   ```batch
   install.bat
   ```

2. **Démarrer l'application**
   ```batch
   start_syncftp.bat
   ```

3. **Configurer via l'interface web**
   - Ouvrir http://127.0.0.1:8765 dans votre navigateur
   - Ajouter vos serveurs FTP/SFTP
   - Créer des tâches de synchronisation

## Installation en tant que service Windows

Pour que SyncFTP démarre automatiquement avec Windows :

1. Clic droit sur `install_service.bat` → **Exécuter en tant qu'administrateur**
2. Le service sera installé et pourra démarrer automatiquement

### Commandes du service

```batch
nssm start SyncFTP      # Démarrer
nssm stop SyncFTP       # Arrêter
nssm restart SyncFTP    # Redémarrer
nssm status SyncFTP     # Vérifier le statut
```

### Démarrage avec Windows (optionnel)

Trois façons de lancer SyncFTP, au choix :

- **Dossier Démarrage (recommandé pour l'icône tray)** : **`install_startup_shortcut.bat`** — sans droits admin. Crée un raccourci dans le dossier Démarrage de votre session : SyncFTP se lance à chaque ouverture de session, **icône et notifications visibles**. Relancer le script permet de supprimer le raccourci. C'est le mode adapté à une application avec icône system tray.
- **Service Windows** : lors de `install_service.bat`, vous choisissez le démarrage **automatique** (réponse `O`) ou **manuel** (réponse `N`, défaut). Pour changer ensuite : **`set_startup_mode.bat`** (admin). Attention : en tant que service Windows (session 0), l'icône tray n'apparaît pas dans votre session.
- **Manuel** : `start_syncftp.bat` à la demande.

Ne cumulez pas le dossier Démarrage et le service en automatique : deux instances tourneraient en même temps (double synchronisation). Le script de raccourci vous avertit si le service est aussi en démarrage automatique.

Pour désinstaller : `uninstall_service.bat` (en administrateur), au choix :
- **Option 1 - Service uniquement** : supprime le service Windows et arrête les processus, mais conserve les fichiers et la configuration (pour une réinstallation)
- **Option 2 - Complète** : après confirmation en tapant `OUI`, supprime tout : service, processus, environnement Python (`venv`), base de données (`data\syncftp.db`), configuration (`data\.env`), logs et le dossier d'installation lui-même

## Utilisation

### Icône System Tray

L'icône dans la zone de notification (en bas à droite) indique le statut :
- 🟢 **Vert** : Actif, prêt
- 🟡 **Jaune** : Synchronisation en cours
- 🔴 **Rouge** : Erreur
- ⚫ **Gris** : En pause

**Clic droit** sur l'icône pour accéder au menu :
- Exécuter maintenant
- Pause/Reprendre
- Paramètres (ouvre l'interface web)
- Ouvrir les logs
- Quitter

### Interface Web

Accessible sur http://127.0.0.1:8765

- **Dashboard** : Vue d'ensemble des serveurs, tâches et activité récente
- **Serveurs** : Gestion des connexions FTP/SFTP/FTPS
- **Tâches** : Configuration des synchronisations
- **Logs** : Historique détaillé des exécutions

### Configuration d'une tâche

1. Ajouter un serveur (nom, hôte, identifiants)
2. Créer une tâche :
   - Dossier local (ex: `C:\Users\Moi\Documents`)
   - Dossier distant (ex: `/backup/documents`)
   - Direction : upload, download ou mirror
   - Planification optionnelle (expression cron)

### Expressions Cron

Format : `minute heure jour mois jour_semaine`

| Expression | Signification |
|------------|---------------|
| `0 */6 * * *` | Toutes les 6 heures |
| `0 2 * * *` | Tous les jours à 2h00 |
| `*/30 * * * *` | Toutes les 30 minutes |
| `0 0 * * 0` | Tous les dimanches à minuit |
| `0 12 * * 1-5` | Du lundi au vendredi à 12h00 |

## Contrôles au démarrage

À chaque démarrage (manuel ou service Windows), SyncFTP vérifie automatiquement, dans un thread séparé qui ne bloque pas l'icône :

1. **Base de données** accessible
2. **Connexion de chaque serveur actif** (timeout de 15 s pour ne pas ralentir le démarrage)
3. **Validité de chaque tâche active** : serveur associé existant et actif, dossier local présent, expression cron remplie si la tâche est planifiée

Le résultat est journalisé dans `logs\syncftp.log` et une notification Windows résume les problèmes détectés (icône rouge en cas d'erreur). Le menu **Contrôler les connexions** (clic droit sur l'icône) permet de relancer ces vérifications à tout moment.

**Rattrapage des synchronisations manquées** : si le service était arrêté à l'heure prévue d'une tâche planifiée, celle-ci est exécutée au redémarrage (fenêtre de rattrapage d'1 heure, exécutions manquées multiples fusionnées en une seule).

## Structure du projet

```
syncftp-windows/
├── tray_app.py              # Application system tray principale
├── core/
│   ├── config.py            # Configuration
│   ├── database.py          # Base de données SQLite
│   ├── sync_engine.py       # Moteur FTP/SFTP
│   ├── scheduler.py         # Planificateur de tâches
│   ├── startup_check.py     # Contrôles au démarrage
│   └── security.py          # Chiffrement des credentials
├── web_config/
│   ├── app.py               # Serveur web FastAPI
│   └── templates/           # Templates HTML
├── data/                    # Données (DB, config)
├── logs/                    # Fichiers de logs
├── install.bat              # Script d'installation
├── start_syncftp.bat        # Démarrage manuel
├── install_service.bat      # Installation service Windows
└── uninstall_service.bat    # Désinstallation service
```

## Sécurité

- Les mots de passe FTP sont **chiffrés** avec AES-256 (Fernet)
- La clé de chiffrement est stockée dans `data/.env` (à personnaliser !)
- L'interface web n'écoute que sur `127.0.0.1` (local uniquement)
- Base de données SQLite avec mode WAL pour la fiabilité

⚠️ **Important** : Changez la `ENCRYPTION_KEY` dans `data/.env` après l'installation !

## Dépannage

### L'icône n'apparaît pas
- Vérifier que l'application tourne (`start_syncftp.bat`)
- Chercher dans les icônes cachées de la zone de notification

### Erreur de connexion FTP
- Vérifier les identifiants dans l'interface web
- Tester la connexion avec le bouton "Test"
- Vérifier le pare-feu Windows

### Le service ne démarre pas
- Vérifier les logs dans `logs/service_stderr.log`
- S'assurer que Python est accessible

## Licence

Libre d'utilisation, modification et distribution.

## Auteur

Créé avec [Mistral Vibe](https://mistral.ai)
