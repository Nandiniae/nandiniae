import { useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { useNavigate, useParams } from "react-router"
import {
    addInvitations,
    deleteInvitation,
    getGetEventQueryKey,
    getGetEventsQueryKey,
    getGetGuestsQueryKey,
    getGetMyEventsQueryKey,
    updateGuest,
    updateInvitation,
    updateMe,
    useGetEvent,
    useGetGuests,
} from "../api/generated/events/events"
import plusIcon from "../assets/icons/plus.png"
import { useAuth } from "../auth/authContext"
import { BackArrow, McScreen } from "./common"
import { TABLIST_BACKGROUND } from "./config"
import {
    errorMessage,
    errorStatus,
    invitationChanges,
    profileChanges,
    toTabEvent,
} from "./eventData"
import { TabList } from "./TabList"
import { useEscapeTo } from "./useEscapeTo"
import { useUnsavedChanges } from "./useUnsavedChanges"

/* Wirft eine Error mit verständlicher Meldung, damit die Tabliste sie anzeigen kann */
async function friendly<T>(promise: Promise<T>, fallback: string): Promise<T> {
    try {
        return await promise
    } catch (error) {
        throw new Error(errorMessage(error, fallback))
    }
}

function EventPage() {
    const navigate = useNavigate()
    const queryClient = useQueryClient()
    const { user, isAdmin, logout, isLoggingOut } = useAuth()
    const eventId = Number(useParams().eventId)
    const valid = Number.isInteger(eventId)

    const event = useGetEvent(eventId, { query: { enabled: valid, retry: false } })
    const canManage = event.data?.view === "full"
    const guests = useGetGuests(undefined, { query: { enabled: canManage } })

    useEscapeTo(() => navigate("/events"))
    const [dirty, setDirty] = useState(false)
    const { dialog: leaveDialog, confirmLeave } = useUnsavedChanges(dirty)

    const refresh = () =>
        Promise.all([
            queryClient.invalidateQueries({ queryKey: getGetEventQueryKey(eventId) }),
            queryClient.invalidateQueries({ queryKey: getGetMyEventsQueryKey() }),
            queryClient.invalidateQueries({ queryKey: getGetEventsQueryKey() }),
            queryClient.invalidateQueries({ queryKey: getGetGuestsQueryKey() }),
        ])

    if (!valid || event.isError || event.isPending) {
        const message = event.isPending && valid
            ? null
            : errorStatus(event.error) === 404 || !valid
              ? "Dieses Event gibt es nicht, oder du bist nicht eingeladen."
              : "Das Event konnte nicht geladen werden. Lade die Seite neu."
        return (
            <McScreen background={TABLIST_BACKGROUND} className="tab-screen">
                {message && (
                    <main className="tab">
                        <p className="tab__header mc-muted">{message}</p>
                    </main>
                )}
                <BackArrow to="/events" label="Zurück zu deinen Events" />
            </McScreen>
        )
    }

    const tabEvent = toTabEvent(event.data, { guestId: user?.guest_id ?? null, isAdmin })

    return (
        <>
        <TabList
            event={tabEvent}
            onDirtyChange={setDirty}
            canManage={canManage}
            isAdmin={isAdmin}
            guests={guests.data}
            onSaveRow={async (row, changes) => {
                try {
                    const profile = profileChanges(changes)
                    if (Object.keys(profile).length > 0) {
                        if (row.isMe) await friendly(updateMe(profile), "Name oder Icon konnten nicht gespeichert werden.")
                        else if (isAdmin && row.guestId !== undefined)
                            await friendly(updateGuest(row.guestId, profile), "Name oder Icon konnten nicht gespeichert werden.")
                    }
                    const invitation = invitationChanges(changes)
                    if (Object.keys(invitation).length > 0 && row.invitationId !== undefined)
                        await friendly(updateInvitation(row.invitationId, invitation), "Antwort konnte nicht gespeichert werden.")
                } finally {
                    await refresh()
                }
            }}
            onRemoveRow={async (row) => {
                if (row.invitationId === undefined) return
                await friendly(deleteInvitation(row.invitationId), "Ausladen hat nicht geklappt.")
                await refresh()
            }}
            onInvite={async (invites) => {
                await friendly(
                    addInvitations(eventId, invites.map((invite) => invite.request)),
                    "Einladen hat nicht geklappt.",
                )
                await refresh()
            }}
            corner={
                isAdmin && (
                    <button
                        className="mc-button mc-button--square"
                        aria-label="Neues Event anlegen"
                        title="Neues Event"
                        onClick={() => navigate("/events/new")}
                    >
                        <img src={plusIcon} alt="" />
                    </button>
                )
            }
            onBack={() => navigate("/events")}
            backLabel="Zurück zu deinen Events"
        />
        {/* unten rechts wie überall sonst; Stil aus auth/LogoutButton.css */}
        <button
            className="mc-button mc-button--small mc-text logout-button"
            disabled={isLoggingOut}
            onClick={() => confirmLeave(logout)}
        >
            Abmelden
        </button>
        {leaveDialog}
        </>
    )
}

export default EventPage
