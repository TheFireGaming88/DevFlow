# DevFlow sul telefono

L'app DevFlow per Android ti avvisa quando il lavoro sul PC è finito e quando serve la tua
approvazione. Da lì puoi consentire o rifiutare, leggere le conversazioni, scrivere richieste
e fermare un'attività. Il lavoro resta sul PC: deve essere acceso, collegato a internet e con
DevFlow aperto.

Serve Android 8 o successivo. Questa guida è scritta per un telefono Samsung.

## 1. Installa l'app

1. Sul PC apri DevFlow e vai in **Telefono**. Inquadra il primo codice con la fotocamera del
   telefono: scarica `DevFlow-Android.apk`. Lo trovi anche nella
   [pagina delle versioni su GitHub](https://github.com/TheFireGaming88/DevFlow/releases/latest).
2. Apri il file scaricato. Android chiede una volta il permesso di installare app dal browser:
   consentilo, torna indietro e premi **Installa**.
3. Se il telefono la blocca, è il **Blocco automatico** di Samsung (Auto Blocker), che ferma
   le app che non arrivano dagli store. Apri **Impostazioni > Sicurezza e privacy > Blocco
   automatico**, disattivalo e apri di nuovo il file.
4. Quando l'app è installata, **riattiva il Blocco automatico**. L'app continua a funzionare.

Installa solo il file che arriva da quella pagina. Per una versione nuova ripeti questi passi
senza togliere l'app: il collegamento con il PC resta. Se il Blocco automatico è attivo, anche
l'aggiornamento viene fermato, quindi va disattivato per quel momento.

## 2. Collega il telefono al PC

1. Sul PC, in **Telefono**, premi **Collega un telefono**. Compare un codice, valido 5 minuti
   e una volta sola.
2. Nell'app premi **Inquadra il codice**, oppure scrivi il codice a mano.
3. L'app mostra "Connesso a" con il nome del tuo PC.

Non mostrare il codice a nessuno: chi lo ha può collegarsi al posto tuo.

<img src="images/phone-collega.png" width="200" alt="Collegare il telefono"> <img src="images/phone-home.png" width="200" alt="Un'approvazione da decidere"> <img src="images/phone-chat.png" width="200" alt="Una conversazione"> <img src="images/phone-scuro.png" width="200" alt="Il tema scuro">

## 3. Lascia arrivare le notifiche

Dopo il collegamento l'app chiede due permessi. Servono tutti e due:

- **Notifiche**, per avvisarti.
- **Restare attiva in background**, perché Android non chiuda l'app per risparmiare batteria.

Se dopo qualche giorno le notifiche arrivano tardi, apri **Impostazioni > Batteria > Limiti per
l'uso in background > App mai in sospensione automatica**, premi **+** e aggiungi DevFlow. Su
alcuni telefoni "Batteria" si trova dentro **Assistenza dispositivo**.

## Che cosa dicono le notifiche

| Notifica | Che cosa significa |
|---|---|
| **Serve la tua approvazione** | Claude è fermo e aspetta. Puoi premere **Rifiuta** o **Consenti** nella notifica. Per consentire, il telefono deve essere sbloccato. |
| **DevFlow ha finito** | Tutte le attività sono terminate e niente è in coda. |
| **Un'attività non è riuscita** | Aprila per leggere che cosa è successo. |
| **DevFlow ha una domanda per te** | Claude ha bisogno di una risposta per iniziare. |
| **In ascolto di** (nome del PC) | Resta sempre, senza suono: Android la richiede a un'app che mantiene una connessione. |

Se manca **Consenti**, la richiesta è troppo lunga per il telefono: puoi rifiutarla lì oppure
leggerla e consentirla sul PC. Nelle impostazioni dell'app scegli quali notifiche ricevere.
Se il telefono nasconde i contenuti sulla schermata di blocco, lì si legge solo il tipo di
notifica.

## Seguire il lavoro in diretta

Nella pagina iniziale, sotto **Al lavoro**, premi **Segui in diretta**. Vedi:

- che cosa sta facendo Claude in questo momento, passo per passo, con l'ora: file letti e modificati, comandi,
  programmi usati, aiutanti, quello che scrive mentre lavora;
- da quanto tempo lavora, con quale modello e impegno, e che cosa hai chiesto;
- le catture e le immagini create: toccale per aprirle;
- le approvazioni che aspettano, il pulsante **Ferma** e quello per aprire la conversazione.

<img src="images/phone-lavoro.png" width="200" alt="Il lavoro in diretta">

I passi arrivano a gruppi, ogni 5-30 secondi, finché la pagina è aperta. Per un lavoro finito premi **Dettagli**
sopra la risposta. Sulla pagina iniziale vedi anche se Roblox Studio e Maya sono collegati e quanto piano hai usato.

## Scrivere dal telefono

Mentre Claude lavora puoi scegliere come inviare:

- **In coda**: la richiesta parte quando il lavoro in corso è finito.
- **In diretta**: Claude la legge appena possibile, mentre lavora.

Sotto il testo scegli anche il modello, l'impegno, che cosa fare al limite di utilizzo e i permessi: scorri la riga
per vederli tutti. Se non li tocchi, valgono quelli del PC. Se per la richiesta è più adatto un altro modello,
il consiglio arriva anche qui, con i suoi pulsanti.

## Se il PC non risponde

1. Controlla che il PC sia acceso, non in sospensione, e collegato a internet.
2. Controlla che DevFlow sia aperto. Sul PC la pagina **Telefono** dice se il collegamento
   funziona.
3. Nell'app premi **Riprova**.

Una richiesta senza risposta può ancora partire se il PC torna raggiungibile entro 2 minuti.
Controlla la conversazione prima di inviarla di nuovo.

## Scollegare il telefono

- Dall'app: **Impostazioni > Scollega**.
- Dal PC: **Telefono > Rimuovi**. Fallo subito se perdi il telefono: da quel momento non
  riceve più niente e non può più inviare nulla.

## Limiti da conoscere

- I messaggi passano da `ntfy.sh`, un servizio gratuito di terzi. Sono cifrati con una chiave
  che hanno solo il tuo PC e il tuo telefono, quindi il servizio non può leggerli. Vede però
  che ci sono messaggi, quando passano, quanto sono grandi e gli indirizzi internet.
- `ntfy.sh` accetta circa 250 messaggi al giorno. Se il limite finisce, le notifiche si fermano
  fino al giorno dopo. Sul PC tutto continua a funzionare. La diretta ne usa al massimo 190, cioè circa 50
  minuti di lavoro seguito senza pause: poi i passi arrivano quando premi **Aggiorna**.
- Le immagini oltre 1 MB si guardano solo sul PC.
