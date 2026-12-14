import "./WOL.css"
import { isAxiosError } from "axios"
import { useEffect } from "react"
import { useNavigate } from "react-router"
import { useWol } from "../api/generated/wol/wol"
import background from "../assets/backgrounds/beach.webp"

function errorMessage(error: unknown) {
    if (isAxiosError(error) && (error.response?.status === 401 || error.response?.status === 403)) {
        return "Melde dich als Admin an, um den PC zu starten."
    }
    return "Startsignal konnte nicht gesendet werden. Versuch es noch einmal."
}

function WOL() {
    const navigate = useNavigate()
    const wol = useWol()

    // Esc führt zurück zu den Unterseiten
    useEffect(() => {
        const onKey = (event: KeyboardEvent) => {
            if (event.key === "Escape") navigate("/subsites")
        }
        window.addEventListener("keydown", onKey)
        return () => window.removeEventListener("keydown", onKey)
    }, [navigate])

    return (
        <div className="wol-screen">
            <img className="wol-screen__world" src={background} alt="" />

            <main className="wol-screen__center">
                <h1 className="visually-hidden">Wake on LAN</h1>

                {wol.isSuccess ? (
                    <p className="mc-message mc-text" role="status">
                        Startsignal gesendet
                    </p>
                ) : (
                    <>
                        <button
                            className="mc-button mc-text"
                            onClick={() => wol.mutate()}
                            disabled={wol.isPending}
                        >
                            {wol.isPending ? "Sende Startsignal…" : "PC starten"}
                        </button>
                        {wol.isError && (
                            <p className="wol-screen__error mc-text" role="alert">
                                {errorMessage(wol.error)}
                            </p>
                        )}
                    </>
                )}
            </main>

            <button className="wol-screen__back" aria-label="Zurück zu den Unterseiten" onClick={() => navigate("/subsites")} />
        </div>
    )
}

export default WOL
