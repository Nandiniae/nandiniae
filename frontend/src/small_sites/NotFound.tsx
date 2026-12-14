import "./NotFound.css"
import { useNavigate } from "react-router"
import background from "../assets/backgrounds/beach.webp"

/* Aufgebaut wie der Verbindungsabbruch-Bildschirm: Titel, graue Begründung, ein Button. */
function NotFound() {
    const navigate = useNavigate()

    return (
        <div className="not-found">
            <img className="not-found__world" src={background} alt="" />

            <main className="not-found__center">
                <h1 className="not-found__title mc-text">Seite nicht gefunden</h1>
                <p className="not-found__reason">Unter dieser Adresse gibt es nichts.</p>
                <button className="mc-button mc-text" onClick={() => navigate("/")}>
                    Zur Startseite
                </button>
            </main>
        </div>
    )
}

export default NotFound
