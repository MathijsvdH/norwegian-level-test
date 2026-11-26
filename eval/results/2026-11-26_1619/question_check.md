# Generated question check

| Model | Passed checks | Avg LLM calls | Avg seconds |
|---|---|---|---|
| qwen3.5:9b | 10/16 | 3.69 | 11.3 |
| gemma4:12b | 16/16 | 3.12 | 8.8 |

Rejected questions per check:

| Model | agreement_error | answer_in_sentence | answer_judged_wrong | distractor_also_correct | invalid_output | repeated_word | too_few_options | wrong_word_class |
|---|---|---|---|---|---|---|---|---|
| qwen3.5:9b | 0 | 0 | 3 | 1 | 3 | 0 | 14 | 14 |
| gemma4:12b | 2 | 3 | 0 | 3 | 0 | 3 | 0 | 4 |

Fill in the last three columns with y/n.

| Model | Level | Area | Topic | Sentence | Options | Answer | Correct Norwegian? | One right answer? | Right level? |
|---|---|---|---|---|---|---|---|---|---|
| qwen3.5:9b | A1 | word_order |  | FAILED |  |  |  |  |  |
| qwen3.5:9b | A1 | noun_gender | nature | ___ solskinnet var hyggelig. | Det / De / En / Den | Det |  |  |  |
| qwen3.5:9b | A1 | verb_tense | technology | Jeg ___ en ny telefon i går. | kjøper / har kjøpt / kjøpte / kjer | kjøpte |  |  |  |
| qwen3.5:9b | A1 | preposition | friends | Jeg har mange venner, men jeg snakker ofte ___ min beste venn. | i / med / av / på | med |  |  |  |
| qwen3.5:9b | A2 | word_order |  | FAILED |  |  |  |  |  |
| qwen3.5:9b | A2 | noun_gender | money | Jeg har ikke nok penger til å kjøpe ___ ny bil. | det / den / en / de | en |  |  |  |
| qwen3.5:9b | A2 | verb_tense | nature | I går ___ solen skinnende da jeg gikk i skogen. | er / har / var / skal | var |  |  |  |
| qwen3.5:9b | A2 | preposition | housing | Vi bor ___ en liten leilighet i sentrum. | i / til / på / ved | i |  |  |  |
| qwen3.5:9b | B1 | word_order |  | FAILED |  |  |  |  |  |
| qwen3.5:9b | B1 | noun_gender | weather | Det er et stormy vær ute, så vi må ta ___ paraply med oss. | en / det / de / den | en |  |  |  |
| qwen3.5:9b | B1 | verb_tense | technology | Da jeg kjøpte den nye laptopen forrige uke, ___ jeg allerede installert programvaren. | har / har hatt / har installert / installerte | har |  |  |  |
| qwen3.5:9b | B1 | preposition |  | FAILED |  |  |  |  |  |
| qwen3.5:9b | B2 | word_order |  | FAILED |  |  |  |  |  |
| qwen3.5:9b | B2 | noun_gender | school | Da hun begynte på universitetet, var ___ opplevelse å bli med i studentforeningen. | de / det / en / den | det |  |  |  |
| qwen3.5:9b | B2 | verb_tense | work | Da jeg forlot jobben i 2015, hadde han allerede ___ alle oppgaver til neste kvartals. | overføre / overført / overfører / overførte | overført |  |  |  |
| qwen3.5:9b | B2 | preposition |  | FAILED |  |  |  |  |  |
| gemma4:12b | A1 | word_order | work | Etterpå ___ på kontoret. | jeg jobber / jobber jeg | jobber jeg |  |  |  |
| gemma4:12b | A1 | noun_gender | money | Jeg har ___ ny bil. | de / en / det / et | en |  |  |  |
| gemma4:12b | A1 | verb_tense | technology | Jeg ___ på mobilen min nå. | så / har sett / ser / se | ser |  |  |  |
| gemma4:12b | A1 | preposition | friends | Jeg går ___ kino med vennene mine. | til / på / etter / i | på |  |  |  |
| gemma4:12b | A2 | word_order | transport | I fjor ___ til Bergen med tog. | jeg reiste / reiste jeg | reiste jeg |  |  |  |
| gemma4:12b | A2 | noun_gender | holidays | Jeg likte ___ nye hotellet vi besøkte i sommer. | den / det / ei / en | det |  |  |  |
| gemma4:12b | A2 | verb_tense | money | Jeg ___ mye penger på kinoen i går. | bruke / brukte / har brukt / bruker | brukte |  |  |  |
| gemma4:12b | A2 | preposition | housing | Jeg bor i en leilighet ___ sentrum av byen. | i / etter / på / med | i |  |  |  |
| gemma4:12b | B1 | word_order | health | Etterpå ___ følte hun seg mye bedre etter en god natts søvn. | hun sov / sov hun | sov hun |  |  |  |
| gemma4:12b | B1 | noun_gender | weather | Jeg liker ikke å gå tur når ___ været er så kaldt. | det / et / den / de | det |  |  |  |
| gemma4:12b | B1 | verb_tense | money | Jeg ___ mye penger på ferien i fjor sommer. | har brukt / bruke / brukte / bruker | brukte |  |  |  |
| gemma4:12b | B1 | preposition | money | Jeg har bestemt meg for å spare penger ___ fremtiden. | til / for / på / med | for |  |  |  |
| gemma4:12b | B2 | word_order | food | Etterpå ___ de lokale produsentene merket en betydelig økning i etterspørselen etter økologiske varer. | produsentene de ble lokale / de lokale ble produsentene / ble de lokale produsentene / de produsentene lokale ble | ble de lokale produsentene |  |  |  |
| gemma4:12b | B2 | noun_gender | sports | For å oppnå toppresultater i idretten må utøveren trene på ___ tekniske ferdigheter gjennom hele sesongen. | ei / et / de / den | de |  |  |  |
| gemma4:12b | B2 | verb_tense | weather | Da meteorologene endelig utstedte varslet, ___ det allerede begynt å regne kraftig i fjellområdene. | begynner / begynte / had / har | had |  |  |  |
| gemma4:12b | B2 | preposition | family | Selv om de har bodd i samme hus i flere tiår, har de aldri klart å komme ___ enighet om arveoppgjøret. | etter / med / til / på | til |  |  |  |
