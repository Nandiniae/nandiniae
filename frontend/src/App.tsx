import { Route, Routes, Navigate } from 'react-router';
import { LogoutButton } from './auth/LogoutButton';
import MainPage from './main/MainPage';
import Subsites from './main/Subsites';
import Disclaimer from './small_sites/Disclaimer';
import NotFound from './small_sites/NotFound';
import WOL from './small_sites/WOL';
import EventEditor from './events/EventEditor';
import EventList from './events/EventList';
import { EventGate } from './events/EventLogin';
import EventPage from './events/EventPage';

function App() {

  return (
    <>
      <Routes>
        <Route path="/" element={<MainPage />} />
        <Route path="subsites" element={<Subsites />} />
        <Route path="wol" element={<WOL />} />
        <Route path="birthday-2026" element={<Navigate to="/events/1" />} />
        <Route path="disclaimer" element={<Disclaimer />} />
        <Route path="events">
          <Route index element={<EventGate><EventList /></EventGate>} />
          <Route path="new" element={<EventGate><EventEditor mode="create" /></EventGate>} />
          <Route path=":eventId" element={<EventGate><EventPage /></EventGate>} />
          <Route path=":eventId/edit" element={<EventGate><EventEditor mode="edit" /></EventGate>} />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Routes>
      <LogoutButton />
    </>
  )
}

export default App
