<p align="center"><img src="src/devflow/web/static/icon-192.png" width="96" alt="DevFlow"></p>

# DevFlow

**Scrivi cosa ti serve, in italiano o in inglese. DevFlow capisce di che lavoro si tratta,
trova le competenze giuste, prepara il contesto e fa lavorare Claude nel tuo progetto. Tu
segui il lavoro, gli scrivi mentre lavora e decidi quanto può fare da solo.**

È un programma per Windows 11 (funziona anche su macOS e Linux) pensato per lo sviluppo di
giochi, prima di tutto su **Roblox** e con **Maya 2027**, ma va bene per qualunque progetto
di programmazione. Usa il tuo abbonamento Claude attraverso Claude Code: niente crediti API.

[English version](README.en.md) · [Problemi e soluzioni](docs/guida-installazione.md) ·
[Limiti noti](KNOWN_LIMITATIONS.md) · [Novità](CHANGELOG.md)

![La chat di DevFlow: una richiesta in italiano, le skill installate per quel lavoro e la risposta](docs/images/chat.png)

> Tutto quello che segue è provato con test automatici, anche su Windows, e con Claude vero.
> I collegamenti a Roblox Studio e a Maya seguono la documentazione ufficiale; durante lo
> sviluppo sono stati provati con programmi sostitutivi, non con le applicazioni vere.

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

Per aggiornare, apri il setup nuovo: riconosce la versione installata e la aggiorna. Chat,
progetti, skill e impostazioni restano, e del database viene tenuta una copia di prima. Per disinstallare
usa le impostazioni di Windows; i tuoi dati restano in `%LOCALAPPDATA%\DevFlow` finché non
elimini la cartella.

## Cosa succede quando scrivi una richiesta

1. **DevFlow la legge** (2 o 3 secondi): riconosce la lingua, l'area di lavoro e se c'è da
   costruire qualcosa o solo da rispondere. Ne prepara una versione in inglese per il modello,
   sempre accompagnata dalle tue parole, che hanno la precedenza. Se chiedi più cose ne fa un
   elenco di punti, che vedi sotto il messaggio: Claude li riceve numerati e li spunta alla fine.
2. **Cerca le skill adatte** su skills.sh e GitHub, le confronta e ti propone al massimo le due
   più utili spiegando perché. Le installa solo se dici di sì.
3. **Prepara il contesto**: istruzioni del progetto, convenzioni trovate nei file, file
   pertinenti, lezioni che hai approvato, cosa vi siete detti prima.
   Se la richiesta ha bisogno di Maya o di Roblox Studio, prova prima se rispondono. Se uno manca si
   ferma, ti dice quale e aspetta: riparte da solo appena lo apri, oppure prosegue senza se lo dici tu.
4. **Fa lavorare Claude** nella cartella del progetto e, se collegati, in Roblox Studio e Maya,
   per tutto il tempo che serve. Il modello che hai scelto fa da architetto: decide, tiene per sé
   le parti difficili e affida le altre ad aiutanti Sonnet e Haiku, anche più insieme. Vedi ogni
   passo e ogni immagine mentre arrivano.
5. **Lavora da solo o ti chiede il permesso**, come preferisci: vedi
   [Quanto può fare da solo](#quanto-può-fare-da-solo). I file nella cartella del progetto li
   modifica in ogni caso senza chiedere: sotto la risposta trovi l'elenco, le differenze e il
   pulsante per annullare, che conserva per 30 giorni ciò che toglie.
6. **Punta al risultato migliore.** Prima di iniziare Claude decide cosa distingue un lavoro
   eccellente da uno normale, poi confronta il risultato con quei criteri. Per ciò che si guarda, un
   revisore separato osserva immagini, modelli o video e dice cosa non va. **Se alleghi delle
   immagini, sono il metro**: le vedono anche gli aiutanti e il revisore.
7. **Controlla il risultato** con i comandi del progetto (test, StyLua, selene, build Rojo) e, se
   qualcosa fallisce, fa correggere entro un limite. Se Claude dice di non aver finito un punto che
   poteva finire, DevFlow lo fa continuare, al massimo due volte.
8. **Ti risponde nella tua lingua** dicendo cosa ha fatto, cosa ha verificato e cosa no. Le
   lezioni utili diventano memoria solo se le approvi.

## Scrivere mentre Claude lavora

Durante un'attività i pulsanti di invio sono due:

- **Invia in diretta** (Ctrl + Invio): Claude legge il messaggio appena finisce il passo in corso,
  senza fermarsi. Serve per correggere la rotta: "usa il blu", "lascia stare quel file". Accanto
  al messaggio compare quando è stato letto.
- **Metti in coda** (Alt + Invio): è una richiesta nuova, che parte quando il lavoro in corso è
  finito.

Se il lavoro finisce prima che un messaggio in diretta sia letto, il messaggio passa in coda:
non si perde.

## Quale modello usa

Accanto alla casella scegli modello e impegno. In partenza sono **Opus** e **alto**.

Quando invii una richiesta, DevFlow valuta quanto è difficile. Se un'altra scelta è più adatta te lo
dice prima di iniziare, con il motivo: per esempio Haiku per cambiare un colore, Sonnet per uno script
semplice, Opus per un gioco intero. Tu scegli:

- **Usa Sonnet · medio**: vale solo per questa richiesta;
- **Tieni Opus · alto**: parte con la tua scelta;
- **Segui sempre il consiglio**: da ora in poi DevFlow non chiede più e usa il consiglio.

Senza risposta, dopo 3 minuti parte con la tua scelta. In **Opzioni** puoi cambiare idea o spegnere i
consigli.

## Codice sicuro

Nei giochi Roblox Claude tiene sul server tutto ciò che conta: monete, oggetti, danni, probabilità,
chiavi e dati dei giocatori. Il client chiede, il server controlla e decide. Alla fine DevFlow rilegge da
solo gli script scritti e, se trova un punto che un cheater potrebbe usare, lo fa correggere prima della
risposta. Trova i buchi più evidenti, non tutti: prima di pubblicare un gioco con acquisti o scambi chiedi
anche una revisione ("cerca exploit in questo sistema").

## Quanto può fare da solo

Il menu accanto al modello vale per la conversazione:

- **Automatico** (predefinito): Claude lavora senza chiedere. A ogni azione un controllo di
  sicurezza di Claude Code ferma quelle che sembrano pericolose. Ciò che accade dentro Roblox
  Studio o Maya si annulla solo lì: salva una copia prima dei lavori grandi.
- **Accetta modifiche**: Claude modifica da solo i file del progetto e chiede prima di comandi,
  script e azioni nei programmi collegati. Per ogni programma puoi scegliere cosa chiede, dalla
  pagina **Progetti**.

Se il tuo piano o il modello non hanno la modalità automatica, DevFlow continua con **Accetta
modifiche** e te lo dice.

## Quando finisce il limite del piano

Se Claude raggiunge il limite di 5 ore, DevFlow aspetta che si azzeri e continua da solo dallo stesso
punto. È attivo da subito. Sotto la casella del messaggio puoi toglierlo o scegliere **quante finestre
da 5 ore** può usare ogni richiesta: la prima conta, quindi "fino a 3" vuol dire al massimo due riprese.

- La chat dice a che ora riparte. Con **Ferma** annulli l'attesa.
- DevFlow deve restare aperto. Mentre lavora o aspetta chiede a Windows di non andare in sospensione;
  se chiudi il coperchio del portatile il PC può sospendersi lo stesso, e il lavoro riparte al risveglio.
- Il limite settimanale non viene aspettato, perché possono volerci giorni: DevFlow si ferma e lo dice.

## Modelli, mappe e interfacce in Roblox Studio

- **I modelli fatti in Maya arrivano nel place come vere MeshPart**, con le loro texture e, se devono
  muoversi, con le articolazioni. DevFlow li salva come risorse del tuo gioco.
- **Pubblica il place una volta** (in Studio: File > Publish to Roblox; può restare privato). Senza un gioco
  pubblicato Roblox non ha dove salvare mesh e immagini, e DevFlow te lo chiede.
- **Gli studs sono quelli di Roblox**, piccoli e quadrati, sui blocchi, sui modelli e nelle interfacce.
- **Le icone possono essere le tue.** DevFlow cerca nei Documenti una cartella di icone, oppure la
  scegli tu in **Impostazioni**. Claude ne prende una solo se vale almeno quanto quella che disegnerebbe.
- **Un gioco è finito quando è stato provato.** Claude lo avvia e cerca pezzi rimasti in aria, modelli
  senza texture, mappe spoglie, icone mancanti e testi tagliati, poi corregge.

## I documenti che scrive

I file `.md` nominati nella chat si aprono con un clic: **Formattato** per leggerli, **Originale** per il
testo così com'è. Non serve cercarli nelle cartelle.

## Le immagini del lavoro

Le catture che Claude fa in Roblox Studio o in Maya, e le immagini che apre, compaiono mentre
lavora e restano sotto la risposta. Un clic le apre a tutto schermo: frecce per scorrerle, un altro
clic per la grandezza reale.

## Video, immagini e suoni

Scrivi per esempio "fammi una miniatura e un trailer di 20 secondi per il mio gioco". Claude fa il
regista: parte da un gancio per i primi due secondi, scelto fra più idee, e costruisce il resto perché
chi guarda resti fino alla fine. Poi disegna, monta, guarda e ascolta il risultato come uno
sconosciuto che scorre il feed, e corregge. Il risultato compare nella conversazione, da guardare, ascoltare e salvare;
i file restano nella cartella `media` del progetto.

- **Può fare:** miniature, icone, copertine, titoli animati, trailer, clip verticali per TikTok e
  Shorts, con musica ed effetti sonori registrati, messi a tempo con l'immagine.
- **Può usare:** immagini e video tuoi, foto dei modelli in Maya, catture di Roblox Studio e, su
  Windows, riprese delle finestre di Roblox, Roblox Studio e Maya (senza l'audio del gioco).
- **Come funziona:** le scene sono pagine disegnate da Microsoft Edge o Google Chrome, fotogramma per
  fotogramma. Il video lo mette insieme FFmpeg, un programma gratuito: la prima volta DevFlow ti
  chiede se può scaricarlo (39 MB) e controlla che sia il file previsto. Lo chiede una volta sola.
- **Vede e sente i video**, i suoi e quelli che alleghi (fino a 500 MB): "guarda questo trailer e
  fanne uno con lo stesso ritmo". DevFlow gli dà i fotogrammi dei momenti in cui succede qualcosa e,
  sulla stessa linea del tempo, movimento, tagli, volume, battute della musica, nomi dei suoni e parole
  dette. La prima volta chiede se può scaricare gli strumenti d'ascolto (74 MB, più 375 MB quando in un
  video qualcuno parla). Tutto resta sul PC.
- **Non può fare:** immagini o filmati realistici come quelli dei generatori AI, e voci. Claude non ha
  un vero udito: legge ciò che gli strumenti riconoscono, e può sfuggirgli se una musica è bella.

Più materiale vero del gioco gli dai, migliore è il risultato.

## Dal telefono

L'app per Android ti avvisa quando DevFlow ha finito tutto, quando qualcosa non riesce e quando
serve il tuo permesso. Da lì puoi rispondere, scrivere richieste e seguire il lavoro, anche fuori
casa. Il lavoro resta sul PC, che deve essere acceso con DevFlow aperto.

1. In DevFlow apri **Telefono** e inquadra il primo codice per scaricare l'app.
2. Premi **Collega un telefono** e inquadra il secondo codice con l'app.

I messaggi passano dal servizio [ntfy.sh](https://ntfy.sh), cifrati con una chiave che hanno solo il
tuo PC e il tuo telefono. Guida completa, Samsung compresi: [docs/telefono.md](docs/telefono.md).

## Le aree di lavoro

DevFlow riconosce l'area da solo; puoi anche sceglierla tu nelle opzioni del messaggio.

| Area | Cosa puoi aspettarti | Cosa serve |
|---|---|---|
| Programmazione | Il punto più solido: Luau e Roblox, ma anche altri linguaggi, con sistemi riutilizzabili, test, controlli e un revisore per le modifiche grandi | niente altro |
| Design UI | Menu, HUD, negozi e interfacce 3D in dieci stili pronti (studs, simulator, neon, anime, pixel fantasy e altri), con icone proprie e animazioni, adattati allo schermo piccolo; controllo a occhio dentro Studio | Roblox Studio collegato |
| Modellazione 3D | Creature, pet, personaggi e oggetti rifiniti e colorati, costruiti nella tua scena, guardati da più lati, controllati nella geometria e portati nel place come mesh vere | Maya collegato; Studio per portarli nel gioco |
| Regia video | Trailer, clip brevi e titoli animati con suono, dalle riprese o disegnati | niente altro |
| Immagini e miniature | Miniature, icone e copertine, controllate anche in piccolo | niente altro |
| Effetti visivi | Fendenti, esplosioni, fulmini, aure e portali a molti strati: mesh animate fatte apposta, fiamme e lame disegnate fotogramma per fotogramma come in un anime, scintille, detriti, fumo, terreno che si crepa, con un'anteprima filmata | Roblox Studio; Maya per le mesh |
| Luci e atmosfera | L'atmosfera giusta per il gioco e per gli stili già scelti: sole, ombre, aria, lampade, meteo e giorno che passa, controllata nelle catture | Roblox Studio collegato |
| Mappe e mondi | Ambienti a strati di profondità da un piano con dati: terreno, edifici, piante, luce e aria, prova in gioco | Roblox Studio collegato |
| Rig e animazione | Animazioni fluide in più stili (realistico, anime, cartoon, esagerato, pesante), con piedi fermi a terra, capelli e vestiti che seguono e volti che cambiano; cutscene con più inquadrature e attori; tutto visto come filmato prima di entrare nel gioco; scheletri | Maya o Studio collegati |
| Texture e materiali | Texture dipinte con sfumature di colore, motivi e materiali procedurali; nessuna fotografia | Maya o Studio collegati |
| Sculpting 3D | Creature, cavalcature e boss con piani netti, armature e posa, costruiti con script; non i pori e le rughe di una scultura realistica | Maya collegato |
| Suoni | Oltre 250 registrazioni vere (colpi, lame, magia, creature, passi, interfaccia) e 14 musiche in stili diversi, scelte su ciò che si vede e messe a tempo; altre cercate online con il tuo sì; dove e come suonano nel gioco; nessuna voce | niente altro |
| Game design e testi | Economia, progressione, documenti, dialoghi, traduzioni | niente altro |

## Gli stili e il repertorio

La pagina **Repertorio** mostra tutti gli stili che DevFlow conosce, con un'immagine o una breve clip, una
descrizione e le parole per richiamarli. **Usa nel prompt** mette lo stile nel tuo messaggio; puoi
anche scriverne il nome tu, in italiano o in inglese: "un lupo *in stile studs*", "un attacco *con un
effetto dominio anime*".

| Cosa | Stili |
|---|---|
| Modelli | Roblox moderno, anime a inchiostro, studs, fatto di blocchi, pet tenero, dark fantasy, low poly, dipinto a mano, fantascienza |
| Effetti | dominio anime, aura di potere, cosmico, ingranaggi e tempo, lama elementale, colpo di tuono, scoppio cartoon |
| Animazioni | realistica, anime, cartoon, esagerata, pesante, cutscene, posa da combattimento, corsa, colpo pesante, combo di spada, rimbalzo elastico, volo, assemblaggio |
| Interfacce | studs, simulator lucida, vetro al neon, negozio 3D con studs, menu editoriale inclinato, HUD a inchiostro strappato, fantasy in pixel, negozio anime, indice di personaggi anime, profilo cosmico |
| Luci e atmosfera | ora d'oro, giorno limpido, nuvoloso, alba nella nebbia, crepuscolo viola, chiaro di luna, notte al neon, tempesta, terrore, luce di torce, brace e cenere, acque profonde, tossico, sogno, cielo da anime. Ognuna vale per qualsiasi mappa e stile |
| Ambienti | Roblox moderno studs, studs, Roblox moderno, simulator, cartoon, dark fantasy, futuristico, anime, a blocchi, low poly, horror. Ognuno vale per qualsiasi luogo: lobby, villaggio, giungla, deserto, miniera, arena |

![Nove stili di modelli](docs/images/stili-modelli.jpg)

![Nove dei dieci stili di interfaccia](docs/images/stili-interfacce.jpg)

![Nove degli undici stili di ambiente, ognuno in tre luoghi](docs/images/ambienti.jpg)

![Nove atmosfere: la stessa strada e altri due luoghi, cambia solo la luce](docs/images/luci.jpg)

- **Luci e atmosfera**: se non dici quale vuoi, Claude sceglie la luce adatta al gioco e agli stili già usati.
  Può anche cambiarla mentre si gioca: zone con un'atmosfera propria, temporali, un giorno che passa, torce vive.

- **Ogni stile ha un lavoro finito alle spalle**: Claude parte da lì, non da zero. Ombre dipinte, tratti,
  studs o contorni fanno parte dello stile fin dall'inizio.
- **Un tuo stile**: allega immagini o un video che ti piacciono e chiedi di farne uno stile. Lo trovi poi nel
  repertorio, con le sue parole.
- **La libreria** raccoglie modelli, effetti, animazioni e moduli di codice pronti. Quando Claude costruisce
  qualcosa di riutilizzabile lo mette lì, per gli altri tuoi progetti.

Le immagini del repertorio sono fatte con il visualizzatore 3D di DevFlow: in Roblox Studio luci e
colori possono cambiare un po'.

## Come impara

- **Pollice su o giù** sotto ogni risposta, con due parole se vuoi. Anche ciò che correggi scrivendo ("le
  corna più grandi") viene letto.
- Ne nascono regole brevi per quel progetto, usate dalle richieste successive. Una regola detta una volta
  pesa poco, una ripetuta pesa di più.
- Le trovi tutte in **Esperienza**, dove puoi cambiarle o toglierle.

## Il gestore delle skill

Una *skill* è una pagina di istruzioni esperte per un tipo di lavoro, pubblicata da altri. Un
buon esempio: come salvare i dati dei giocatori su Roblox senza perderli.

- **Proposte**: per ogni nuova attività DevFlow cerca, scarta ciò che non c'entra e ti mostra
  cosa fa la skill, da dove viene, licenza, stelle, file contenuti e il motivo della proposta.
  Tiene conto dei tuoi programmi: con Roblox Studio e Maya sul PC, "fammi un menu" o "modella
  una spada" portano a skill per Roblox e per Maya, anche in un progetto ancora vuoto.
- **Ricerca**: nella pagina **Skill** puoi cercarle tu, leggerle per intero e installarle per un
  progetto o per tutti.
- **Skill per Blender**: molte skill 3D sono scritte per Blender. Se lavori in Maya, DevFlow cerca anche
  quelle e, quando ne accetti una, ne riscrive le istruzioni per Maya (uno o due minuti). Dove la licenza
  non lo permette aggiunge solo una spiegazione. L'originale resta accanto.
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

In **Accetta modifiche** le letture partono da sole, mentre modifiche agli script, codice Luau e
prove in gioco chiedono il tuo permesso; il menu accanto al collegamento cambia questa regola.

**Basta farlo una volta.** Finché DevFlow è aperto tiene pronto il collegamento: puoi aprire Studio prima
o dopo, chiudere un place e aprirne un altro. Negli altri progetti DevFlow collega Studio e Maya da solo quando
servono. Sotto le conversazioni, il pallino accanto a **Roblox Studio** e **Maya** è verde quando sono collegati,
giallo mentre DevFlow riprova. Se resta giallo per più di un minuto con Studio aperto, controlla che l'opzione
MCP di Studio sia attiva.

*Prima prova consigliata:* "Elenca gli script del place aperto e dimmi cosa fa ciascuno".

## Collegare Maya 2027

1. In DevFlow apri **Progetti**, scegli il progetto e premi **Collega Maya scripting**.
2. Riavvia Maya. Da qui in poi apre la connessione a ogni avvio e la riapre se si chiude; per non volerlo,
   spegni **Apri la connessione quando Maya si avvia**.

In **Accetta modifiche** ogni script ti viene mostrato e parte solo dopo il tuo sì; in
**Automatico** lo valuta il controllo di sicurezza di Claude Code. Un solo Annulla in Maya toglie
tutto ciò che uno script ha fatto nella scena. Finché Maya è aperto con questa opzione, anche altri programmi del
tuo computer possono usare la connessione, perché Maya non prevede una password.

Il server ufficiale di Autodesk (Maya 2027.3 o successivo) si può aggiungere per leggere la
scena: vedi la [guida](docs/guida-installazione.md).

*Prima prova consigliata:* "Dimmi cosa c'è nella scena, poi crea una sfera chiamata prova".

**Come nascono i modelli.** Claude sceglie prima lo stile e ne scrive i numeri. Se non chiedi altro è il
*Roblox moderno*: piani netti con spigoli vivi, forme grandi che finiscono a punta, piastre a strati, una
sola luce che brilla. Per gli altri stili (cucciolo tenero, dark fantasy, anime, low poly, studs, verso il
realistico) basta una parola nella richiesta, vedi [Gli stili](#gli-stili-e-il-repertorio); se il progetto ha già dei modelli, segue quelli. Poi
costruisce forme, viso, ciò che cresce e l'armatura, dipinge una sfumatura su ogni pezzo e una linea di
luce su ogni spigolo, e mette il modello in posa. Lo guarda da più lati e corregge i tre punti più
deboli. Un controllo cerca buchi, facce rovesciate e troppi triangoli per Roblox (20.000 per mesh). Per
un risultato migliore allega un'immagine di riferimento.

![Un ariete della tempesta con armatura dorata, corna ad anelli, lana fatta di lame e fulmini](docs/images/ariete-tempesta.jpg)

*Questo ariete è l'esempio che Claude riceve con la guida: due script, 7.700 triangoli. È mostrato dal
visualizzatore 3D di DevFlow, senza Maya: lì e in Roblox Studio l'aspetto può cambiare un po'.*

## Tutte le funzioni

**Chat e attività**
- conversazioni per progetto, con ricerca, allegati e immagini;
- scelta di modello ed effort, messaggi in diretta o in coda, più attività in parallelo su
  progetti diversi;
- aiutanti Sonnet e Haiku guidati dal modello scelto, nessun limite di tempo;
- ripresa da sola dopo il limite di 5 ore, per quante finestre vuoi;
- catture e immagini del lavoro nella conversazione, a tutto schermo;
- immagini, video e suoni realizzati, da guardare e ascoltare nella conversazione;
- video e suoni allegati, che Claude guarda e ascolta;
- elenco dei punti chiesti, e i punti rimasti aperti ripresi da soli;
- "Prima il piano": un riassunto di requisiti e dubbi prima di iniziare, con la possibilità di
  correggerlo e di procedere passo per passo;
- ricerca sul web con le fonti citate;
- ripresa dopo un'interruzione, notifiche quando un'attività finisce o ha bisogno di te, sul PC
  e sul telefono;
- avviso e pulsante quando esce una versione nuova di Claude Code.

**Controllo**
- modalità automatica o con conferme, per ogni conversazione; permessi una volta sola o per tutta
  l'attività; quali strumenti possono partire da soli;
- elenco dei file cambiati da ogni attività, con le differenze e il pulsante per annullare, in
  qualsiasi cartella;
- controlli del progetto eseguiti da DevFlow, non dichiarati dal modello.

**Memoria**
- repertorio di stili e libreria di lavori riutilizzabili in tutti i progetti;
- regole imparate dai tuoi giudizi e dalle tue correzioni, visibili e removibili;
- lezioni proposte dalle attività riuscite, usate solo dopo la tua approvazione;
- workflow riutilizzabili con versioni, confronto e ritorno alla precedente.

**Interfaccia**
- italiano e inglese, tema chiaro, scuro o come Windows. La lingua dell'interfaccia non
  influenza le richieste: scrivi sempre come preferisci.

Tutto è disponibile anche da terminale con il comando `devflow`: vedi [docs/cli.md](docs/cli.md).

## I tuoi dati

Chat, progetti e impostazioni restano sul tuo computer, in `%LOCALAPPDATA%\DevFlow`. Il server
del programma risponde solo a questo computer. Se colleghi un telefono, i messaggi tra i due
passano cifrati da ntfy.sh, che ne vede solo orari, dimensioni e indirizzi IP. Le richieste e i file che Claude legge vanno ad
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
