<p align="center"><img src="src/devflow/web/static/icon-192.png" width="96" alt="DevFlow"></p>

# DevFlow

**Scrivi cosa ti serve, in italiano o in inglese. DevFlow capisce di che lavoro si tratta,
trova le competenze giuste, prepara il contesto, fa lavorare Claude nel tuo progetto e ti
chiede il permesso prima di ogni azione delicata.**

È un programma per Windows 11 (funziona anche su macOS e Linux) pensato per lo sviluppo di
giochi, prima di tutto su **Roblox** e con **Maya 2027**, ma va bene per qualunque progetto
di programmazione. Usa il tuo abbonamento Claude attraverso Claude Code: niente crediti API.

[English version](README.en.md) · [Problemi e soluzioni](docs/guida-installazione.md) ·
[Limiti noti](KNOWN_LIMITATIONS.md) · [Novità](CHANGELOG.md)

![La chat di DevFlow: una richiesta in italiano, le skill installate per quel lavoro e la risposta](docs/images/chat.png)

> **Versione candidata.** Tutto quello che segue è provato con test automatici, anche su
> Windows, e con Claude vero. I collegamenti a Roblox Studio e a Maya seguono la
> documentazione ufficiale ma finora hanno incontrato solo programmi sostitutivi: la prima
> prova con le applicazioni vere è la tua.

## Installazione

1. Procurati **`DevFlow-Setup-<versione>.exe`** e aprilo. Non servono diritti di
   amministratore. Lo trovi nella pagina [Releases](../../releases), se la versione è già stata
   pubblicata lì. Altrimenti apri [Actions](../../actions), scegli l'ultima esecuzione con il
   segno verde e, in fondo, sotto **Artifacts**, scarica **DevFlow-Setup**: è uno zip che
   contiene il setup.
2. Se Windows mostra "PC protetto da Windows", scegli **Ulteriori informazioni**, poi
   **Esegui comunque**: il programma non ha una firma digitale a pagamento.
3. Apri **DevFlow** dal desktop o dal menu Start. La prima schermata ti accompagna:
   - **Claude Code**: se manca, un pulsante apre il suo installatore ufficiale e un altro
     l'accesso al tuo account (serve un piano Pro o superiore);
   - **il progetto**: scegli la cartella del gioco con la finestra di Windows;
   - **i collegamenti**: Roblox Studio e Maya, se li usi.

Consigliato, non obbligatorio: [Node.js](https://nodejs.org), per cercare skill anche su skills.sh
oltre che su GitHub. Se il progetto usa [Git](https://git-scm.com/downloads/win), DevFlow lo usa
per vedere e annullare ciò che ogni attività ha cambiato; altrimenti tiene copie sue per 30 giorni.

Per aggiornare, apri il setup nuovo: chat, progetti e impostazioni restano. Per disinstallare
usa le impostazioni di Windows; i tuoi dati restano in `%LOCALAPPDATA%\DevFlow` finché non
elimini la cartella.

## Cosa succede quando scrivi una richiesta

1. **DevFlow la legge** (2 o 3 secondi): riconosce la lingua, l'area di lavoro e se c'è da
   costruire qualcosa o solo da rispondere. Ne prepara una versione in inglese per il modello,
   sempre accompagnata dalle tue parole, che hanno la precedenza.
2. **Cerca le skill adatte** su skills.sh e GitHub, le confronta e ti propone al massimo le due
   più utili spiegando perché. Le installa solo se dici di sì.
3. **Prepara il contesto**: istruzioni del progetto, convenzioni trovate nei file, file
   pertinenti, lezioni che hai approvato, cosa vi siete detti prima.
4. **Fa lavorare Claude** nella cartella del progetto e, se collegati, in Roblox Studio e Maya.
   Vedi ogni passo mentre accade.
5. **Ti chiede il permesso** per comandi, script e modifiche nelle applicazioni. Rispondi nella
   chat e il lavoro riprende da lì. I file nella cartella del progetto li modifica invece senza
   chiedere: sotto la risposta trovi l'elenco, le differenze e il pulsante per annullare, che
   conserva per 30 giorni ciò che toglie.
6. **Controlla il risultato** con i comandi del progetto (test, StyLua, selene, build Rojo) e, se
   qualcosa fallisce, fa correggere entro un limite.
7. **Ti risponde nella tua lingua** dicendo cosa ha fatto, cosa ha verificato e cosa no. Le
   lezioni utili diventano memoria solo se le approvi.

## Le aree di lavoro

DevFlow riconosce l'area da solo; puoi anche sceglierla tu nelle opzioni del messaggio.

| Area | Cosa puoi aspettarti | Cosa serve |
|---|---|---|
| Programmazione | Il punto più solido: Luau e Roblox, ma anche altri linguaggi, con test e controlli | niente altro |
| Design UI | Menu, HUD, negozi, adattati allo schermo piccolo; controllo a occhio dentro Studio | Roblox Studio collegato |
| Modellazione 3D | Oggetti low e mid poly costruiti con script nella tua scena, controllati con foto della vista | Maya collegato |
| Effetti visivi | Particelle, scie, esplosioni, tempi ed effetti legati alle abilità | Roblox Studio collegato |
| Mappe e mondi | Struttura, luci, arredo di base, prova in gioco | Roblox Studio collegato |
| Rig e animazione | Scheletri, pose chiave, tween e controllo dal codice | Maya o Studio collegati |
| Texture e materiali | Materiali e texture procedurali; nessuna immagine dipinta o generata | Maya o Studio collegati |
| Sculpting 3D | Una mesh di base con le forme principali, non il dettaglio artistico finito | Maya collegato |
| Suoni | Dove e come suonano, elenco dei suoni che servono; **nessun audio creato** | file audio tuoi |
| Game design e testi | Economia, progressione, documenti, dialoghi, traduzioni | niente altro |

## Il gestore delle skill

Una *skill* è una pagina di istruzioni esperte per un tipo di lavoro, pubblicata da altri. Un
buon esempio: come salvare i dati dei giocatori su Roblox senza perderli.

- **Proposte**: per ogni nuova attività DevFlow cerca, scarta ciò che non c'entra e ti mostra
  cosa fa la skill, da dove viene, licenza, stelle, file contenuti e il motivo della proposta.
  Tiene conto dei tuoi programmi: con Roblox Studio e Maya sul PC, "fammi un menu" o "modella
  una spada" portano a skill per Roblox e per Maya, anche in un progetto ancora vuoto.
- **Ricerca**: nella pagina **Skill** puoi cercarle tu, leggerle per intero e installarle per un
  progetto o per tutti.
- **Sicurezza**: viene installata esattamente la versione che hai visto. DevFlow toglie permessi
  automatici, hook e comandi che partirebbero da soli, e non propone skill con segni di pericolo.
  Resta comunque testo scritto da sconosciuti: leggilo prima di accettare.
- **Gestione**: interruttore, versione, numero di usi, aggiornamento con le differenze in vista,
  ritorno alla versione precedente, rimozione. Se dici no, per quel progetto non la ripropone.

![La pagina Skill: ricerca, provenienza, licenza e installazione](docs/images/skill.png)

### Sempre attive: caveman e ponytail

Due skill sono comprese nel programma e valgono in ogni chat, dal primo messaggio:

- [caveman](https://github.com/JuliusBrussee/caveman), livello **ultra**: risposte molto brevi, per
  consumare meno token. Domande e avvisi di sicurezza restano frasi complete.
- [ponytail](https://github.com/DietrichGebert/ponytail), livello **full**: la modifica più piccola
  che risolve tutto, senza codice in più.

Per toglierle in una chat scrivi "stop caveman" o "stop ponytail". Per toglierle ovunque aggiungi
`styles = []` sotto `[skills]` nel file `config.toml` della cartella dei dati, poi riavvia DevFlow.

## Collegare Roblox Studio

1. In Studio apri **Assistant**, poi **... > Manage MCP Servers**, attiva **Enable Studio as MCP
   server** e apri il tuo place.
2. In DevFlow apri **Progetti**, scegli il progetto e premi **Collega Roblox Studio**. DevFlow prova subito
   il collegamento e ti dice se funziona.

Le letture partono da sole; modifiche agli script, codice Luau e prove in gioco chiedono il tuo
permesso. Puoi cambiare questa regola in ogni momento.

*Prima prova consigliata:* "Elenca gli script del place aperto e dimmi cosa fa ciascuno".

## Collegare Maya 2027

1. In DevFlow apri **Progetti**, scegli il progetto, premi **Collega Maya scripting** e attiva
   **Apri la connessione quando Maya si avvia**.
2. Riavvia Maya.

Ogni script ti viene mostrato e parte solo dopo il tuo sì; un solo Annulla in Maya toglie tutto
ciò che ha fatto nella scena. Finché Maya è aperto con questa opzione, anche altri programmi del
tuo computer possono usare la connessione, perché Maya non prevede una password.

Il server ufficiale di Autodesk (Maya 2027.3 o successivo) si può aggiungere per leggere la
scena: vedi la [guida](docs/guida-installazione.md).

*Prima prova consigliata:* "Dimmi cosa c'è nella scena, poi crea una sfera chiamata prova".

## Tutte le funzioni

**Chat e attività**
- conversazioni per progetto, con ricerca, allegati e immagini;
- scelta di modello ed effort, coda dei messaggi, più attività in parallelo su progetti diversi;
- "Prima il piano": un riassunto di requisiti e dubbi prima di iniziare, con la possibilità di
  correggerlo e di procedere passo per passo;
- ricerca sul web con le fonti citate;
- ripresa dopo un'interruzione, notifiche quando un'attività finisce o ha bisogno di te.

**Controllo**
- permessi una volta sola o per tutta l'attività; quali strumenti possono partire da soli;
- elenco dei file cambiati da ogni attività, con le differenze e il pulsante per annullare, in
  qualsiasi cartella;
- controlli del progetto eseguiti da DevFlow, non dichiarati dal modello.

**Memoria**
- lezioni proposte dalle attività riuscite, usate solo dopo la tua approvazione;
- workflow riutilizzabili con versioni, confronto e ritorno alla precedente.

**Interfaccia**
- italiano e inglese, tema chiaro, scuro o come Windows. La lingua dell'interfaccia non
  influenza le richieste: scrivi sempre come preferisci.

Tutto è disponibile anche da terminale con il comando `devflow`: vedi [docs/cli.md](docs/cli.md).

## I tuoi dati

Chat, progetti e impostazioni restano sul tuo computer, in `%LOCALAPPDATA%\DevFlow`. Il server
del programma risponde solo a questo computer. Le richieste e i file che Claude legge vanno ad
Anthropic attraverso Claude Code, come se lo usassi da solo; le ricerche di skill mandano a
GitHub e skills.sh solo poche parole in inglese sull'argomento. DevFlow non vede la tua password
e non raccoglie statistiche.

Se sul computer c'è una chiave `ANTHROPIC_API_KEY`, DevFlow la toglie dalle esecuzioni e ferma
quelle che risultassero a pagamento, così usi sempre e solo il tuo abbonamento.

## Per chi sviluppa

[Struttura del codice e test](docs/development.md) ·
[Stato di ogni requisito](IMPLEMENTATION_STATUS.md) ·
[Decisioni di architettura](ARCHITECTURE_DECISIONS.md) · [Roadmap](ROADMAP.md) ·
[Integrazione con Claude](docs/claude-integration.md) ·
[Specifica del prodotto](DEVFLOW_MASTER_SPEC.md)
