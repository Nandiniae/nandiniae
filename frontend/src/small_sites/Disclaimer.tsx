import "./Disclaimer.css"
import { useNavigate } from "react-router"
import background from "../assets/backgrounds/beach.webp"

/* Hinweise nach den Minecraft Usage Guidelines; aufgebaut wie die 404-Seite */
function Disclaimer() {
    const navigate = useNavigate()

    return (
        <div className="disclaimer">
            <img className="disclaimer__world" src={background} alt="" />

            <main className="disclaimer__center">
                <h1 className="disclaimer__title mc-text">Hinweise</h1>
                <p className="disclaimer__text">
                    NOT AN OFFICIAL MINECRAFT PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH MOJANG OR MICROSOFT.
                </p>
                <p className="disclaimer__text">
                    Minecraft, die Schrift, Texturen und andere Minecraft-Assets auf dieser Seite gehören Mojang AB.
                </p>
                <p className="disclaimer__text">
                    <a
                        className="disclaimer__link mc-text"
                        href="https://aka.ms/MinecraftJavaLicenses"
                        target="_blank"
                        rel="noopener noreferrer"
                    >
                        Copyright Mojang AB
                    </a>
                </p>
                <button className="mc-button mc-text disclaimer__button" onClick={() => navigate("/")}>
                    Zur Startseite
                </button>
            </main>
        </div>
    )
}

export default Disclaimer
