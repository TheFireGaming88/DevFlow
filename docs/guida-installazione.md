# DevFlow: installazione, collegamenti e problemi

Guida di riferimento per Windows 10/11. Il quadro generale è nel README; per macOS e Linux
vedi in fondo.

## 1. Installare

1. Apri **DevFlow-Setup-<versione>.exe**. Non servono diritti di amministratore.
2. Se Windows avvisa che il programma è sconosciuto: **Ulteriori informazioni > Esegui
   comunque**. Il programma non ha una firma digitale a pagamento.
3. Alla fine lascia la spunta su **Avvia DevFlow**.

I programmi vanno in `%LOCALAPPDATA%\Programs\DevFlow`, i tuoi dati in
`%LOCALAPPDATA%\DevFlow`. Per aggiornare apri il setup nuovo e premi
**Aggiorna**: i dati restano. Se DevFlow 1.0.0 è aperto, chiudi prima la sua finestra; dalla
1.1.0 in poi il setup si offre di chiuderlo, mai mentre lavora a un'attività. Prima di
cambiare il database DevFlow ne tiene una copia in `backups`, nella cartella dei dati.

Quando esce un Claude Code più recente, in basso a sinistra compare **Aggiorna Claude Code**.

## 2. Claude Code

DevFlow lavora attraverso Claude Code e il tuo account Claude (piano Pro o superiore). Nella
prima schermata, o in **Sistema**:

1. **Installa Claude Code** apre una finestra con l'installatore ufficiale di Anthropic.
2. **Accedi** apre l'accesso nel browser.
3. **Controlla di nuovo** conferma che è tutto pronto.

DevFlow non chiede e non salva credenziali di Claude, e non usa crediti API: se nel sistema c'è
`ANTHROPIC_API_KEY`, la toglie dalle esecuzioni.

Consigliato: [Node.js](https://nodejs.org), per cercare skill anche su skills.sh. Git non è
necessario: le modifiche di un'attività si vedono e si annullano in qualsiasi cartella.

## 3. Il primo progetto

1. Apri **Progetti**, dai un nome al progetto e scegli la cartella. Conviene che sia un
   repository Git.
2. Torna alla chat, scegli il progetto e scrivi la richiesta.
3. Quando Claude ha bisogno di un permesso, o DevFlow ti propone una skill, la domanda compare
   nella chat: rispondi e il lavoro riprende.

Chiudendo la finestra DevFlow si spegne. Se un'attività è ancora in corso ti avvisa, la porta a
termine e poi si chiude; riaprilo per rispondere a una domanda rimasta in sospeso.

## 4. Collegare Roblox Studio

In Roblox Studio (versione aggiornata, con l'accesso fatto):

1. Apri **Assistant**, poi **... > Manage MCP Servers**.
2. Attiva **Enable Studio as MCP server** e apri il tuo place.

In DevFlow: **Progetti > Roblox Studio > Collega**. DevFlow scrive il server nel
file `.mcp.json` del progetto, lo approva e prova il collegamento. Se va bene leggi
"connected" con l'elenco degli strumenti.

Da riga di comando: `devflow connect roblox-studio --project NOME`.

Nelle conversazioni in **Accetta modifiche** gli strumenti che leggono soltanto partono da soli e
quelli che modificano (script, Luau, playtest) chiedono la tua approvazione. Puoi cambiare questa
scelta nel menu accanto al server. In **Automatico** decide il controllo di sicurezza di Claude
Code.

Prima prova consigliata: *"Elenca gli script del place aperto e dimmi cosa fa ciascuno"*.

## 5. Collegare Maya 2027

Sono due collegamenti distinti, e puoi usarli insieme.

**A. Modificare la scena (Maya scripting).** In **Accetta modifiche** ogni script viene mostrato
nella chat e parte solo dopo il tuo sì; in **Automatico** lo valuta il controllo di sicurezza di
Claude Code. Un solo Annulla in Maya toglie tutto quello che uno script ha fatto nella scena.

1. In DevFlow: **Progetti > Maya scripting > Collega**.
2. Attiva **Apri la connessione quando Maya si avvia** e riavvia Maya. DevFlow aggiunge poche
   righe segnate al file `userSetup.py` di Maya e toglie solo quelle se spegni l'opzione.

Non c'è nessuna porta da scrivere e niente da incollare: Maya prende da solo la prima porta libera
e DevFlow la trova. La porta che Maya mostra in **Preferences > MCP** (da 27210 a 27219) è di un
altro collegamento, quello del punto B.

Finché la connessione è aperta, qualunque programma sul tuo computer può eseguire codice in Maya,
perché quella porta non ha password. Se non vuoi, lascia l'opzione spenta: senza, DevFlow non può
modificare la scena.

**B. Leggere la scena (server ufficiale Autodesk, Maya 2027.3 o più recente).**

1. **Windows > Settings/Preferences > Preferences > MCP**: attiva **Maya MCP Server**,
   lascia **Read-only**, metti **New token on** su **Demand** (altrimenti il token cambia a
   ogni avvio di Maya), premi **Save** e poi **OK**.
2. Premi **Copy** accanto a **mcp.json entry**.
3. In DevFlow: **Progetti > Maya 2027 > Collega**, incolla e conferma.
4. Maya chiede **Connect MCP server?**: premi **OK** in Maya entro un minuto. Lo chiede a ogni
   collegamento, quindi anche quando parte un'attività che usa questo server.

Secondo la documentazione Autodesk, la parte che esegue script di questo server non
funziona con Claude Code da terminale: per modificare la scena usa il collegamento A.
Se il token è cambiato, copia di nuovo l'entry e ripeti il punto 3.

Prima prova consigliata: *"Dimmi cosa c'è nella scena, poi crea una sfera chiamata prova"*.

## 6. Se qualcosa non va

| Problema | Cosa fare |
|---|---|
| Non sai da dove partire | la pagina **Sistema**, oppure `devflow doctor --connect` |
| Claude Code non trovato o non collegato | i pulsanti nella prima schermata, poi **Controlla di nuovo** |
| DevFlow non si apre | leggi il messaggio che compare: dice dove sono i log |
| Claude Code "Da aggiornare" | **Sistema > Aggiorna Claude Code**, poi **Controlla di nuovo** |
| "Claude Code non ha più l'accesso" | **Sistema > Accedi di nuovo**, poi rimanda la richiesta |
| Studio non è collegato | Studio aperto con il tuo place, opzione MCP attiva, poi **Prova** |
| Maya non risponde | riavvia Maya una volta, con **Apri la connessione quando Maya si avvia** attivo nella pagina **Progetti** |
| Maya ha rifiutato il token | copia l'entry aggiornata e collega di nuovo |
| Nessuna skill da skills.sh | installa Node.js e riavvia DevFlow |
| Chiede il permesso anche in **Automatico** | dopo più azioni fermate di seguito Claude Code torna a chiedere; se all'inizio compare l'avviso che la modalità automatica non è disponibile, il tuo piano o il modello non la prevedono |
| Un'attività sembra ferma prima che Claude risponda | premi **Mostra dettagli**: l'ultima riga dice cosa sta aspettando (la copia dei file, al massimo un minuto, oppure l'avvio di Claude e quali programmi non rispondono). **Ferma** funziona sempre, al massimo entro mezzo minuto |
| "Le modifiche ai file di questa attività non si potranno annullare" | la copia dei file non è finita in un minuto. Il lavoro va avanti lo stesso; se si ripete, scegli come progetto una cartella più piccola |
| Un'attività resta "al lavoro" dopo la risposta | Claude ha lasciato attivo un comando (per esempio un server): l'attività dice quale, **Ferma** lo chiude |
| Un'attività ha rovinato dei file | sotto la risposta premi **File modificati**, poi **Annulla le modifiche**. Ciò che viene tolto resta per 30 giorni nella cartella che puoi aprire da lì |

Se segnali un problema, allega l'uscita di `devflow doctor` e il file di log più recente in
`%LOCALAPPDATA%\DevFlow\logs`.

## 7. Cosa è stato provato e cosa no

I test automatici girano su Windows, macOS e Linux, e l'installazione viene provata su
Windows. I collegamenti a Roblox Studio e Maya seguono la documentazione ufficiale e sono
provati contro programmi sostitutivi, **mai con le applicazioni vere**, che non esistono
nell'ambiente di sviluppo.

## Disinstallare

**Impostazioni di Windows > App > DevFlow > Disinstalla**. I dati in `%LOCALAPPDATA%\DevFlow`
restano finché non elimini la cartella.

## macOS e Linux

Installa Claude Code (`curl -fsSL https://claude.ai/install.sh | bash`) ed esegui
`claude auth login`. Estrai lo ZIP, esegui `sh install.sh` nella cartella e poi `devflow app`.
