import "./MainPage.css"
import { useMemo, type CSSProperties } from "react"
import { Link, useNavigate } from "react-router"
import logo from "../assets/logo.png"
import Panorama from "./Panorama"
import { pickSplash } from "./splashes"

const BIRTHDAY = new Date(2006, 0, 17)

function ageOn(today: Date) {
    let age = today.getFullYear() - BIRTHDAY.getFullYear()
    const hadBirthday =
        today.getMonth() > BIRTHDAY.getMonth() ||
        (today.getMonth() === BIRTHDAY.getMonth() && today.getDate() >= BIRTHDAY.getDate())
    if (!hadBirthday) age--
    return age
}

const age = ageOn(new Date())

function MainPage() {
    const navigate = useNavigate()
    const splash = useMemo(() => pickSplash(), [])
    // Shorter splashes are drawn bigger.
    const splashScale = (1.8 * 100) / (splash.length * 5.5 + 32)

    return (
        <div className="title-screen">
            <Panorama />

            <main className="title-screen__menu">
                <div className="logo">
                    <h1 className="logo__word">
                        <img src={logo} alt="Nandiniae" />
                    </h1>
                    <p className="splash" style={{ "--splash-scale": splashScale } as CSSProperties}>
                        <span>{splash}</span>
                    </p>
                </div>

                <nav className="title-screen__buttons" aria-label="Hauptmenü">
                    <button className="mc-button mc-text" onClick={() => navigate("subsites")}>
                        Unterseiten
                    </button>
                    <button className="mc-button mc-text" onClick={() => navigate("links")}>
                        Weiterleitungen
                    </button>
                </nav>
            </main>

            <footer className="title-screen__footer mc-text">Lilly, {age} Jahre</footer>
            {/* Disclaimer und Lizenzen stehen auf /disclaimer */}
            <Link className="title-screen__copyright mc-text" to="/disclaimer">
                Copyright Mojang AB
            </Link>
        </div>
    )
}

export default MainPage
