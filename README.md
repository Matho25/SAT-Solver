# SAT solver Tetris

## Popis problému
Cieľom je vyriešiť offline Tetris podľa článku *Tetris is Hard, Made Easy*. Je daná počiatočná hracia plocha a konečná postupnosť dielikov. Otázka je, či sa dieliky dajú v danom poradí posúvať a otáčať tak, aby sa celá plocha vyčistila, t. j. aby po položení posledného dielika bola plocha úplne prázdna.

Pravidlá hry použité v kódovaní:

1. Dieliky sú klasické tetromina **I, O, T, S, Z, J, L** .
2. Dielik vstupuje zhora: na ľubovoľnej voľnej pozícii, ktorá sa dotýka horného riadku, v ľubovoľnom otočení. To zodpovedá priestoru *R* nad plochou z článku, kde sa dá dielik voľne otáčať a posúvať.
3. Dielik sa môže pohybovať **doľava, doprava, dole** a **otáčať** sa, vždy len cez voľné políčka. Môže sa teda zasunúť bokom pod previs, čo konštrukcia v článku potrebuje.
4. Dielik sa zastaví len tam, kde sa už nemôže posunúť dole.
5. Potom sa odstránia všetky plné riadky a všetko nad nimi spadne o počet odstránených riadkov pod ním.

### Parametre
- **Šírka plochy**: \( W \)
- **Výška plochy**: \( H \)
- **Počiatočná plocha**: \( H \times W \) políčok, každé plné alebo prázdne
- **Postupnosť dielikov**: \( P_1, \dots, P_N \)


### Pozície dielika
Pozícia dielika je trojica \( s = (r, x, y) \): otočenie \( r \) a ľavý horný roh ohraničujúceho štvorca \( (x, y) \). Každej pozícii zodpovedá množina štyroch políčok \( \mathit{cells}(s) \).

### Rozhodovacie premenné
- \( occ_{t,i,j} \): políčko \( (i, j) \) je plné pred položením dielika \( t \) (\( t = 0..N \)).
- \( R^k_{t,s} \): dielik \( t \) sa vie dostať do pozície \( s \) (vrstva \( k \) výpočtu dosiahnuteľnosti, pozri nižšie).
- \( place_{t,C} \): dielik \( t \) sa lockne na množine políčok \( C \) (pozície s rovnakými políčkami sa zlúčia do jednej premennej).
- \( mid_{t,i,j} \): políčko je plné po lockntí dielika \( t \), ešte pred odstránením riadkov.
- \( full_{t,i} \): riadok \( i \) je po Locknutí plný.
- \( cnt_{t,i,k} \): pod riadkom \( i \) je presne \( k \) plných riadkov (\( k \le 4 \), lebo dielik zasahuje najviac do 4 riadkov).
- Pomocné premenné pre kódovanie „presne jedna“.

### Obmedzenia (constrainty)
1. **Počiatočný stav a cieľ**:
   \[
   occ_{0,i,j} = \text{počiatočná plocha}, \qquad \neg occ_{N,i,j} \;\; \forall i, j
   \]

2. **Dosiahnuteľnosť** (pre každý dielik \( t \)): pozícia môže byť označená ako dosiahnuteľná len vtedy, keď je voľná a vedie do nej ťah z inej dosiahnuteľnej pozície alebo je to vstupná pozícia:
   \[
   R_{t,s} \Rightarrow \neg occ_{t,i,j} \quad \forall (i,j) \in \mathit{cells}(s)
   \]
   \[
   R^0_{t,(r,x,y)} \Rightarrow R_{t,(r,x,y-1)} \quad \text{(ťah dole; neplatí pre vstupné pozície)}
   \]
   \[
   R^{k}_{t,s} \Rightarrow R^{k-1}_{t,s} \lor \bigvee_{q \text{ sused } s \text{ v tom istom riadku}} R^{k-1}_{t,q}
   \]
   kde susedia sú posun doľava, doprava a otočenie o ±90°.

3. **Lock**: dielik sa lockne na práve jednej množine políčok, tá musí byť dosiahnuteľná a dielik pod sebou musí mať oporu:
   \[
   \sum_{C} place_{t,C} = 1, \qquad place_{t,C} \Rightarrow \bigvee_{s:\, \mathit{cells}(s) = C} R_{t,s}
   \]
   \[
   place_{t,C} \Rightarrow \bigvee_{(i,j) \in C,\ (i+1,j) \notin C} occ_{t,i+1,j} \quad \text{(ak dielik neleží na dne)}
   \]

4. **Plocha po locknutí**:
   \[
   mid_{t,i,j} \Leftrightarrow occ_{t,i,j} \lor \bigvee_{C \ni (i,j)} place_{t,C}, \qquad full_{t,i} \Leftrightarrow \bigwedge_{j} mid_{t,i,j}
   \]

5. **Odstránenie plných riadkov**: počítadlo plných riadkov pod každým riadkom a posun riadkov dole:
   \[
   cnt_{t,i,k} \Leftrightarrow (cnt_{t,i+1,k} \land \neg full_{t,i+1}) \lor (cnt_{t,i+1,k-1} \land full_{t,i+1})
   \]
   \[
   occ_{t+1,i',j} \Leftrightarrow \bigvee_{i + k = i'} \big( cnt_{t,i,k} \land \neg full_{t,i} \land mid_{t,i,j} \big)
   \]

---

## Zakódovanie do CNF
Na zakódovanie do CNF boli použité tieto metódy:
- **Premenné**: Premenné sa číslujú postupne pri vytváraní (trieda `CNF`), indexy sa ukladajú do polí a slovníkov, aby sa dal model spätne dekódovať.
- **Ekvivalencie** (\( \Leftrightarrow \) s OR a AND) sú zakódované 
- **Presne jedna pozícia** pre každý dielik: klauzula „aspoň jedna“, 
- **Dosiahnuteľnosť**: Žiadny ťah nevedie nahor, preto sa pozície spracúvajú po riadkoch zhora nadol. V rámci jedného riadku sa prechod (doľava, doprava, otočenie) rozvinie do \( K \) vrstiev, kde \( K \) je počet pozícií v riadku; to stačí na akúkoľvek jednoduchú cestu. Kódujú sa iba implikácie „premenná \( R \) je pravdivá ⇒ existuje dôvod“. Solver teda nemôže „podvádzať“ a označiť nedosiahnuteľnú pozíciu ako dosiahnuteľnú, a opačný smer nie je potrebný.
- **Odstránenie riadkov**: Počítadlo plných riadkov je obmedzené na \( k \le 4 \). Počiatočná plocha nesmie obsahovať plný riadok.

---

## Užívateľská dokumentácia
### Spustenie skriptu
Pre spustenie použite príkaz:
```bash
python3 tetris_sat.py -i input.in -o formula.cnf -s glucose-syrup -v 1
```
- `-i` vstupný súbor s inštanciou (predvolene `input.in`)
- `-o` výstupný súbor s CNF formulou (predvolene `formula.cnf`)
- `-s` SAT solver (predvolene `glucose-syrup`) 
- `-v` verbosita solvera (0 alebo 1)

### Formát vstupu
Súbor `input.in` musí obsahovať:
```
<W> <H>
<H riadkov plochy, zhora nadol; '#' = plné políčko, '.' = prázdne>
<postupnosť dielikov (I O T S Z J L)>
```

### Výstup
- **CNF formát**: Súbor `formula.cnf` v DIMACS formáte obsahujúci klauzuly.
- **Výsledok**: Vypíše sa výstup SAT solvera. Ak je formula splniteľná, model sa preloží do čitateľnej podoby: pre každý dielik sa vypíše, na ktorých políčkach sa lockol, a plocha v tom okamihu; nakoniec sa vypíše prázdna plocha. Ak je nesplniteľná, vypíše sa, že plochu nie je možné vyčistiť.


## Popis priložených inštancií
1. **Malá SAT inštancia** (`small_sat.in`):
   - Plocha 4×5, dieliky T a L.
   - T sa musí zasunúť doľava pod plávajúci blok na \( (2,0) \), čo pri obyčajnom páde rovno dole nejde. L potom naraz doplní riadky 2, 3 a 4 a plocha je prázdna.
2. **Malá UNSAT inštancia** (`small_unsat.in`):
   - Rovnaká plocha, dieliky v poradí L a T.
   - L sa dá do dier položiť štyrmi spôsobmi. V troch z nich zostanú diery, ktoré nie sú spojené, takže ich jeden T nevyplní. V štvrtom sa hneď vymaže spodný riadok, plocha klesne a zostane diera v tvare T, do ktorej sa T nevie dostať cez medzeru širokú 1 políčko.
3. **Veľká SAT inštancia**:

   | Inštancia | Dielikov | Premenných | Klauzúl | Čas  |
   |---|---|---|---|---|
   |small_sat.in|2|1102|4794|0.095s|
   |small_unsat.in|2|1102|4794|0.087s|
   |big_sat.in|11|69622|336593|25.675s|
   
   
