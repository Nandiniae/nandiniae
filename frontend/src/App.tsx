import { Link, Route, Routes } from 'react-router';
import MainPage from './main/MainPage';
import Subsites from './main/Subsites';

function App() {

  return (
    <Routes>
      <Route path="/" element={<MainPage />} />
      <Route path="subsites" element={<Subsites />} />
      <Route path="*"
            element={
              <div className="panel">
                <h1>404</h1>
                <h2>Page not found</h2>
                <p>That page doesn't exist. <Link to="/">Go to the start page</Link>.</p>
              </div>
            }
          />
    </Routes>
  )
}

export default App
