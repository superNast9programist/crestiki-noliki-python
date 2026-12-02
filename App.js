import React, { useState, useEffect, useRef } from 'react';
import './App.css';

const API_URL = "http://localhost:8000/graphql";
const WS_URL = "ws://localhost:8000/ws/game"; 

const gqlRequest = async (query) => {
  try {
    const res = await fetch(API_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query })
    });
    const json = await res.json();
    return json.data;
  } catch (err) { return null; }
};

function App() {
  const [board, setBoard] = useState(Array(9).fill(""));
  const [currentPlayer, setCurrentPlayer] = useState("X");
  const [winner, setWinner] = useState(null);
  const [myRole, setMyRole] = useState(null);
  const [status, setStatus] = useState("Подключение...");
  const [history, setHistory] = useState([]);
  
  const socketRef = useRef(null);

  const loadHistory = async () => {
    const data = await gqlRequest(`query { gameHistory { id winner createdAt } }`);
    if (data && data.gameHistory) setHistory(data.gameHistory);
  };

  useEffect(() => { loadHistory(); }, []);

  useEffect(() => {
    const ws = new WebSocket(WS_URL);
    socketRef.current = ws;
    
    ws.onopen = () => setStatus("Соединение установлено");
    
    ws.onmessage = (event) => {
      const data = JSON.parse(event.data);
      
      if (data.type === "init") {
        setMyRole(data.role);
        setBoard(data.board.flat());
        setCurrentPlayer(data.current_player);
        setWinner(data.winner);
        setStatus(`Вы играете за: ${data.role}`);
      }
      
      if (data.type === "update") {
        setBoard(data.board.flat());
        setCurrentPlayer(data.current_player);
        setWinner(data.winner);
        
        if (data.winner) {
          setTimeout(() => loadHistory(), 500);
          if (data.winner === 'Draw') setStatus("Ничья! Нажмите кнопку для новой партии.");
          else setStatus(`Победил игрок ${data.winner}! Нажмите кнопку для новой партии.`);
        }
      }

      if (data.type === "error") {
        setStatus(data.message);
        setMyRole(null);
      }
    };

    ws.onerror = () => setStatus("Ошибка соединения!");
    return () => ws.close();
  }, []);

  const handleClick = (index) => {
    const ws = socketRef.current;
    const row = Math.floor(index / 3);
    const col = index % 3;
    if (!ws || winner || board[index] !== "" || currentPlayer !== myRole) return;
    ws.send(JSON.stringify({ row, col }));
  };

  const handleReset = () => {
    const ws = socketRef.current;
    if (ws && myRole) ws.send(JSON.stringify({ action: "reset" }));
  };

  let displayStatus = status;
  if (winner === 'Draw') displayStatus = "Игра окончена. Нажмите кнопку для новой партии.";
  else if (winner) displayStatus = `Игра окончена. Победил ${winner}. Нажмите кнопку для новой партии.`;
  else if (currentPlayer === myRole && !winner && myRole) displayStatus = `Ваш ход (${myRole})`;
  else if (myRole) displayStatus = `Ход соперника (${currentPlayer})...`;

  return (
    <div className="container">
      <div className="game-area">
        <h1>Крестики-Нолики</h1>
        
        <div className="status-text">{displayStatus}</div>

        {!winner && (
            <div className="board">
              {board.map((cell, index) => (
                <div 
                  key={index} 
                  className={`cell ${cell ? 'taken' : ''} ${cell.toLowerCase()}`}
                  onClick={() => handleClick(index)}
                >
                  {cell}
                </div>
              ))}
            </div>
        )}

        <button onClick={handleReset} className="restart-btn">
          Сыграть еще
        </button>
      </div>
      <div className="history-panel">
        <h3>История игр ({history.length})</h3>
        {history.length === 0 ? (
          <p className="empty-history">Пока нет завершенных игр</p>
        ) : (
          <ul className="history-list">
            {history.map((game) => (
              <li key={game.id} className="history-item">
                <span className={`winner-badge ${
                  game.winner === 'X' ? 'x-win' : 
                  game.winner === 'O' ? 'o-win' : 'draw'
                }`}>
                  {game.winner === 'Draw' ? 'Ничья' : `Победил ${game.winner}`}
                </span>
                <span className="game-id">ID: {game.id.slice(0,6)}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

export default App;