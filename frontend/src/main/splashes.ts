/*
 * Gelbe Splash-Texte auf der Hauptseite. Bei jedem Laden wird einer zufällig gewählt.
 */
export const splashes = [
    "Block für Block gebaut!",
    "Jetzt mit Kuchen!",
    "Die Glocke läutet!",
    "Kein Creeper in Sicht!",
    "Seit 2006!",
    "Auch mit Tastatur!",
    "Drück mal Tab!",
    "Pixelgenau!",
    "Fabulous graphics!",
    "100% Lilly!",
    "Mit Liebe gecraftet!",
    "Nur zwei Knöpfe!",
    "Jetzt mit Unterseiten!",
    "Wake on LAN!",
    "Frisch aus dem Ofen!",
    "Danke fürs Vorbeischauen!",
    "Läuft auch am Handy!",
    "Keine Diamanten hier!",
    "Seed: 4813317495702285833",
    "Schau bei konsti.nandiniae.de vorbei!",
]

/* An bestimmten Tagen gibt es einen festen Text. */
const specialDays: Record<string, string> = {
    "1-17": "Alles Gute, Lilly!",
    "12-24": "Frohe Weihnachten!",
    "12-25": "Frohe Weihnachten!",
    "12-26": "Frohe Weihnachten!",
    "1-1": "Frohes neues Jahr!",
    "10-31": "Buh!",
}

export function pickSplash(today = new Date()): string {
    const special = specialDays[`${today.getMonth() + 1}-${today.getDate()}`]
    if (special) return special
    return splashes[Math.floor(Math.random() * splashes.length)]
}
