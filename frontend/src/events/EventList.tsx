import "./EventList.css"
import { useQueryClient } from "@tanstack/react-query"
import { useEffect, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from "react"
import { useNavigate } from "react-router"
import {
    getGetEventsQueryKey,
    useDeleteEvent,
    useGetEvents,
    useGetMyEvents,
} from "../api/generated/events/events"
import type { EventResponse, GuestEventResponse, Reply } from "../api/generated/model"
import { Reply as ReplyValues } from "../api/generated/model"
import joinIcon from "../assets/icons/join.png"
import joinHighlightedIcon from "../assets/icons/join_highlighted.png"
import { useAuth } from "../auth/authContext"
import { McScreen } from "./common"
import { EVENTS_BACKGROUND } from "./config"
import { eventIconUrl, formatDate, NO_REPLY, replyOption } from "./eventData"
import { stripMcCodes } from "./mcFormat"
import { McText } from "./McText"

type Entry = {
    id: number
    name: string
    startsAt: string
    location: string | null
    description: string | null
    iconUrl: string
    /** undefined für den Admin, der selbst nicht eingeladen ist */
    myReply: Reply | null | undefined
    accepted: number
    invited: number
    isHost: boolean
}

function toEntry(event: EventResponse | GuestEventResponse): Entry {
    const replies = event.invitations.map((inv) => inv.reply)
    return {
        id: event.event_id,
        name: event.name,
        startsAt: event.starts_at,
        location: event.location,
        description: event.description,
        iconUrl: eventIconUrl(event),
        myReply: event.view === "guest" ? event.invitation.reply : undefined,
        accepted: replies.filter((reply) => reply === ReplyValues.ACCEPTED).length,
        invited: replies.length,
        isHost: event.view === "guest" && event.invitation.is_host,
    }
}

function Ping({ reply }: { reply: Reply | null | undefined }) {
    const option = replyOption(reply)
    const label = option ? `Deine Antwort: ${option.label}` : reply === undefined ? "Nicht eingeladen" : NO_REPLY.label
    return (
        <img
            className="server-entry__ping"
            src={option?.icon ?? NO_REPLY.icon}
            alt={label}
            title={label}
        />
    )
}

function EventEntry({
    entry,
    selected,
    onSelect,
    onJoin,
}: {
    entry: Entry
    selected: boolean
    onSelect: () => void
    onJoin: () => void
}) {
    // §r, damit die Farbe des Orts nicht ins Datum läuft
    const firstLine = [entry.location, formatDate(entry.startsAt)].filter(Boolean).join("§r, ")
    const description = entry.description?.split("\n")[0] ?? ""

    return (
        <div
            id={`event-entry-${entry.id}`}
            role="option"
            aria-selected={selected}
            aria-label={stripMcCodes(entry.name)}
            className={`server-entry${selected ? " server-entry--selected" : ""}`}
            onClick={onSelect}
            onDoubleClick={onJoin}
        >
            <div
                className="server-entry__icon"
                onClick={(event) => {
                    // Wie im Spiel: Klick auf den Pfeil eines ausgewählten Eintrags betritt ihn
                    if (selected) {
                        event.stopPropagation()
                        onJoin()
                    }
                }}
            >
                <img src={entry.iconUrl} alt="" />
                <span className="server-entry__join" aria-hidden="true">
                    <img className="server-entry__join-idle" src={joinIcon} alt="" />
                    <img className="server-entry__join-hover" src={joinHighlightedIcon} alt="" />
                </span>
            </div>
            <div className="server-entry__name">
                <McText text={entry.name} />
            </div>
            <div className="server-entry__status">
                <span className="server-entry__count" title={`${entry.accepted} von ${entry.invited} haben zugesagt`}>
                    {entry.accepted}/{entry.invited}
                </span>
                <Ping reply={entry.myReply} />
            </div>
            <div className="server-entry__motd">
                <McText text={firstLine} color="#aaaaaa" className="server-entry__line" />
                <McText text={description} color="#aaaaaa" className="server-entry__line" />
            </div>
        </div>
    )
}

function DeleteConfirm({ entry, onDone }: { entry: Entry; onDone: () => void }) {
    const queryClient = useQueryClient()
    const remove = useDeleteEvent({
        mutation: {
            onSuccess: () => {
                queryClient.invalidateQueries({ queryKey: getGetEventsQueryKey() })
                onDone()
            },
        },
    })
    return (
        <main className="server-screen__confirm">
            <h1 className="server-screen__title mc-text">Willst du dieses Event wirklich löschen?</h1>
            <p className="mc-muted server-screen__reason">
                „{stripMcCodes(entry.name)}“ wird für immer verloren sein! Alle Einladungen und Antworten auch.
            </p>
            {remove.isError && (
                <p className="mc-error server-screen__reason" role="alert">
                    Löschen hat nicht geklappt. Versuch es noch einmal.
                </p>
            )}
            <div className="server-screen__row server-screen__row--two">
                <button
                    className="mc-button mc-text"
                    disabled={remove.isPending}
                    onClick={() => remove.mutate({ eventId: entry.id })}
                >
                    Löschen
                </button>
                <button className="mc-button mc-text" autoFocus onClick={onDone}>
                    Abbrechen
                </button>
            </div>
        </main>
    )
}

function EventList() {
    const navigate = useNavigate()
    const { isAdmin, logout } = useAuth()
    const all = useGetEvents(undefined, { query: { enabled: isAdmin } })
    const mine = useGetMyEvents({ query: { enabled: !isAdmin } })
    const query = isAdmin ? all : mine
    const entries = (query.data ?? []).map(toEntry)

    const [selectedId, setSelectedId] = useState<number | null>(null)
    const [confirmDelete, setConfirmDelete] = useState(false)
    const listRef = useRef<HTMLDivElement>(null)

    const selected = entries.find((entry) => entry.id === selectedId) ?? null
    const join = (entry: Entry | null) => entry && navigate(`/events/${entry.id}`)

    // Esc führt zurück zu den Unterseiten
    useEffect(() => {
        const onKey = (event: KeyboardEvent) => {
            if (event.key === "Escape" && !confirmDelete) navigate("/subsites")
        }
        window.addEventListener("keydown", onKey)
        return () => window.removeEventListener("keydown", onKey)
    }, [navigate, confirmDelete])

    // ausgewählten Eintrag im sichtbaren Bereich halten
    useEffect(() => {
        if (selectedId !== null) document.getElementById(`event-entry-${selectedId}`)?.scrollIntoView({ block: "nearest" })
    }, [selectedId])

    const onListKey = (event: ReactKeyboardEvent) => {
        if (entries.length === 0) return
        const index = entries.findIndex((entry) => entry.id === selectedId)
        const moveTo = (i: number) => {
            event.preventDefault()
            setSelectedId(entries[Math.max(0, Math.min(entries.length - 1, i))].id)
        }
        if (event.key === "ArrowDown") moveTo(index < 0 ? 0 : index + 1)
        else if (event.key === "ArrowUp") moveTo(index < 0 ? entries.length - 1 : index - 1)
        else if (event.key === "Home") moveTo(0)
        else if (event.key === "End") moveTo(entries.length - 1)
        else if (event.key === "Enter" && selected) {
            event.preventDefault()
            join(selected)
        }
    }

    if (confirmDelete && selected) {
        return (
            <McScreen background={EVENTS_BACKGROUND} className="server-screen server-screen--confirm">
                <DeleteConfirm
                    entry={selected}
                    onDone={() => {
                        setConfirmDelete(false)
                        listRef.current?.focus()
                    }}
                />
            </McScreen>
        )
    }

    const canEdit = !!selected && (isAdmin || selected.isHost)

    let placeholder: string | null = null
    if (query.isPending) placeholder = "Events werden geladen…"
    else if (query.isError) placeholder = "Events konnten nicht geladen werden. Lade die Seite neu."
    else if (entries.length === 0)
        placeholder = isAdmin
            ? "Noch keine Events. Leg mit „Event hinzufügen“ das erste an."
            : "Du bist noch zu keinem Event eingeladen."

    return (
        <McScreen background={EVENTS_BACKGROUND} className="server-screen">
            <header className="server-screen__header">
                <h1 className="server-screen__title mc-text" id="events-title">
                    Deine Events
                </h1>
                <button className="mc-button mc-button--small mc-text server-screen__logout" onClick={logout}>
                    Abmelden
                </button>
            </header>

            <div
                ref={listRef}
                className="server-screen__list"
                role="listbox"
                tabIndex={0}
                aria-labelledby="events-title"
                aria-activedescendant={selected ? `event-entry-${selected.id}` : undefined}
                onKeyDown={onListKey}
                onFocus={() => {
                    if (selectedId === null && entries.length > 0) setSelectedId(entries[0].id)
                }}
            >
                {placeholder ? (
                    <p className={`server-screen__placeholder ${query.isError ? "mc-error" : "mc-muted"}`}>{placeholder}</p>
                ) : (
                    entries.map((entry) => (
                        <EventEntry
                            key={entry.id}
                            entry={entry}
                            selected={entry.id === selectedId}
                            onSelect={() => setSelectedId(entry.id)}
                            onJoin={() => join(entry)}
                        />
                    ))
                )}
            </div>

            <footer className="server-screen__footer">
                <div className="server-screen__row server-screen__row--two">
                    <button className="mc-button mc-text" disabled={!selected} onClick={() => join(selected)}>
                        Event anschauen
                    </button>
                    <button className="mc-button mc-text" disabled={!isAdmin} onClick={() => navigate("/events/new")}>
                        Event hinzufügen
                    </button>
                </div>
                <div className="server-screen__row server-screen__row--three">
                    <button
                        className="mc-button mc-text"
                        disabled={!canEdit}
                        onClick={() => selected && navigate(`/events/${selected.id}/edit`)}
                    >
                        Bearbeiten
                    </button>
                    <button className="mc-button mc-text" disabled={!isAdmin || !selected} onClick={() => setConfirmDelete(true)}>
                        Löschen
                    </button>
                    <button className="mc-button mc-text" onClick={() => navigate("/subsites")}>
                        Zurück
                    </button>
                </div>
            </footer>
        </McScreen>
    )
}

export default EventList
