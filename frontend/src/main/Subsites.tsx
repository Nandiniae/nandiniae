

import { useNavigate } from "react-router"
import background from "../assets/background.png"
import bell from "../assets/bell.png"
import cake from "../assets/cake.png"

function Slot({itemPic ,link,hoverName}){
    return(<>
    <img className="itme" src={itemPic}/>
    <button onClick={ () => useNavigate()(link)} name={hoverName}></button>
    </>)

}

function EmptySlot(){
    return <button />
}

function Subsites(){
    return (
        <>
        <img className="background" src={background}/>
        <div className="chest">
            <Slot itemPic={bell} link="wol" hoverName="Wake on Lan" />
            <Slot itemPic={cake} link="birthday-2026" hoverName="Geburtstag 2026" />
            {// loop to double chest of empty slots
            }
        </div>
        </>
    )
}

export default Subsites