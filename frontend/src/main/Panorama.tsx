import "./Panorama.css"
import background from "../assets/backgrounds/winter.webp"

/*
 * Rotating title-screen panorama: the camera sits
 * inside a cube with one screenshot on each face and slowly turns around.
 *
 * Drop six screenshots into src/assets/panorama/ named panorama_0 … panorama_5
 * (0 front, 1 right, 2 back, 3 left, 4 up, 5 down – same order as in a resource pack).
 * Until all six exist, the single background.webp slowly pans instead.
 */
const faceFiles = import.meta.glob<string>("../assets/panorama/panorama_[0-5].{png,jpg,jpeg,webp}", {
    eager: true,
    import: "default",
})

const faces = [0, 1, 2, 3, 4, 5].map(
    (i) => Object.entries(faceFiles).find(([path]) => path.includes(`panorama_${i}.`))?.[1],
)

const hasCube = faces.every(Boolean)

const faceTransforms = [
    "rotateY(0deg)",
    "rotateY(-90deg)",
    "rotateY(-180deg)",
    "rotateY(-270deg)",
    "rotateX(-90deg)",
    "rotateX(90deg)",
]

function Panorama() {
    if (!hasCube) {
        return (
            <div className="panorama panorama--flat" aria-hidden="true">
                <img src={background} alt="" />
            </div>
        )
    }

    return (
        <div className="panorama" aria-hidden="true">
            <div className="panorama__camera">
                <div className="panorama__cube">
                    {faces.map((src, i) => (
                        <div
                            key={i}
                            className="panorama__face"
                            style={{ backgroundImage: `url(${src})`, transform: `${faceTransforms[i]} translateZ(calc(var(--cube) / -2))` }}
                        />
                    ))}
                </div>
            </div>
        </div>
    )
}

export default Panorama
