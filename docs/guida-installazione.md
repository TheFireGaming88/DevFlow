# DevFlow: installazione e primo uso

Guida per Windows 10/11. Per macOS vedi in fondo.

## 1. Cosa serve

- **Python 3.11 o più recente, 64 bit.** Se manca, l'installatore propone di
  installarlo con winget; altrimenti scaricalo da <https://www.python.org/downloads/>.
- **Claude Code**, collegato al tuo account Claude (piano Pro o superiore). In PowerShell:

  ```powershell
  irm https://claude.ai/install.ps1 | iex
  ```

  Poi apri un **nuovo** terminale ed esegui `claude auth login`.
- **Git** (consigliato): serve per vedere e annullare le modifiche fatte da un task.
  <https://git-scm.com/downloads/win>

DevFlow usa il tuo accesso a Claude Code. Non chiede e non salva credenziali di Claude, e
non usa crediti API: se nel sistema c'è `ANTHROPIC_API_KEY`, la toglie dalle esecuzioni.

## 2. Installare DevFlow

1. Estrai **tutto** lo ZIP in una cartella (non avviarlo da dentro lo ZIP).
2. Doppio clic su **Install DevFlow.cmd**. Se Windows mostra un avviso perché il file viene
   da internet: *Ulteriori informazioni > Esegui comunque*.
3. Alla fine l'installatore esegue `devflow doctor`, che dice cosa manca e come rimediare.

Non servono diritti di amministratore. I programmi vanno in
`%LOCALAPPDATA%\Programs\DevFlow`, i tuoi dati in `%LOCALAPPDATA%\DevFlow`.
Per aggiornare, ripeti gli stessi passi con lo ZIP nuovo: i dati restano.

## 3. Avviare

Apri **DevFlow** dal menu Start o dal desktop: si apre una finestra nera (il server, da
lasciare aperta) e il browser su <http://127.0.0.1:8765/>. Per fermarlo: `Ctrl+C` nella
finestra.

1. Vai su **Projects** e aggiungi un progetto con la cartella del gioco o della scena.
   Conviene che la cartella sia un repository git (`git init`).
2. Torna alla chat, scegli il progetto, scrivi una richiesta e scegli modello ed effort.
3. Se Claude chiede un permesso, la richiesta compare in **Approvals**: approvi o rifiuti,
   poi premi **Resume task**.

## 4. Collegare Roblox Studio

In Roblox Studio (versione aggiornata, con l'accesso fatto):

1. Apri **Assistant**, poi **... > Manage MCP Servers**.
2. Attiva **Enable Studio as MCP server** e apri il tuo place.

In DevFlow: **Projects > Connect Roblox Studio > Connect**. DevFlow scrive il server nel
file `.mcp.json` del progetto, lo approva e prova il collegamento. Se va bene leggi
"connected" con l'elenco degli strumenti.

Da riga di comando: `devflow connect roblox-studio --project NOME`.

Gli strumenti che leggono soltanto partono da soli; quelli che modificano (script, Luau,
playtest) chiedono la tua approvazione. Puoi cambiare questa scelta nel menu accanto al
server.

Prima prova consigliata: *"Elenca gli script del place aperto e dimmi cosa fa ciascuno"*.

## 5. Collegare Maya 2027

Sono due collegamenti distinti, e puoi usarli insieme.

**A. Modificare la scena (DevFlow).** Ogni script viene mostrato in **Approvals** e parte
solo dopo il tuo sì; un solo Annulla in Maya toglie tutto quello che ha fatto lo script.

1. In Maya apri lo **Script Editor**, scheda **Python**, ed esegui:

   ```python
   import maya.cmds as cmds; cmds.commandPort(name="127.0.0.1:7002", sourceType="python")
   ```

2. In DevFlow: **Projects > Connect Maya scripting (DevFlow) > Connect**.

La porta va riaperta a ogni avvio di Maya. Finché è aperta, qualunque programma sul tuo
computer può eseguire codice in Maya: la porta non ha password. Per chiuderla:

```python
import maya.cmds as cmds; cmds.commandPort(name="127.0.0.1:7002", close=True)
```

**B. Leggere la scena (server ufficiale Autodesk, Maya 2027.3 o più recente).**

1. **Windows > Settings/Preferences > Preferences > MCP**: attiva **Maya MCP Server**,
   lascia **Read-only**, premi **Save**.
2. Premi **Copy** accanto a **mcp.json entry**.
3. In DevFlow: **Projects > Connect Maya 2027**, incolla e premi **Connect**.
4. Maya chiede se accettare il collegamento: conferma. Lo chiede a ogni collegamento.

Secondo la documentazione Autodesk, la parte che esegue script di questo server non
funziona con Claude Code da terminale: per modificare la scena usa il collegamento A.
Se Maya genera un token nuovo a ogni avvio, copia di nuovo l'entry e ripeti il punto 3.

Prima prova consigliata: *"Dimmi cosa c'è nella scena, poi crea una sfera chiamata prova"*.

## 6. Se qualcosa non va

| Problema | Cosa fare |
|---|---|
| Non sai da dove partire | `devflow doctor --connect` controlla tutto, compresi Studio e Maya |
| "not signed in" | `claude auth login` in un nuovo terminale |
| "port 8765 is already in use" | DevFlow è già aperto, oppure `devflow serve --port 8766` |
| Studio: "not connected" | Studio aperto, opzione MCP attiva, poi **Test** |
| Maya: "nothing listens" | esegui di nuovo il comando della porta nello Script Editor |
| Maya: "refused the token" | copia l'entry aggiornata e collega di nuovo |
| Un task ha rovinato dei file | `devflow task changes ID`, poi `devflow task revert ID` |

Se segnali un problema, allega l'uscita di `devflow doctor` e il file di log più recente in
`%LOCALAPPDATA%\DevFlow\logs`.

## 7. Cosa è stato provato e cosa no

I test automatici girano su Windows, macOS e Linux, e l'installazione viene provata su
Windows. I collegamenti a Roblox Studio e Maya seguono la documentazione ufficiale e sono
provati contro programmi sostitutivi, **mai con le applicazioni vere**, che non esistono
nell'ambiente di sviluppo. La tua è la prima prova reale: per questo la versione è una
*release candidate*.

## Disinstallare

```powershell
powershell -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\Programs\DevFlow\uninstall.ps1"
```

I dati in `%LOCALAPPDATA%\DevFlow` restano finché non elimini la cartella.

## macOS

Installa Claude Code (`curl -fsSL https://claude.ai/install.sh | bash`) ed esegui
`claude auth login`. Poi, nella cartella estratta: `sh install.sh`, e infine
`devflow serve --open`.
