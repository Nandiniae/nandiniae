import "./MainPage.css"
import background from "../assets/background.png"
import { useNavigate } from "react-router"

function MainPage(){
    return(
        <>
        <img className="background" alt="" src={background} />
        <button onClick={ () => useNavigate()("subsites")}></button>
        </>
    )
}

export default MainPage