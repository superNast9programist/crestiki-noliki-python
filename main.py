import asyncio
from datetime import datetime
from typing import List, Optional, Dict
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from strawberry.fastapi import GraphQLRouter
import strawberry
import uuid

@strawberry.type
class GameMove:
    row: int
    col: int
    player: str

@strawberry.type
class GameSession:
    id: str
    board: List[List[str]]
    current_player: str
    winner: Optional[str] = None
    moves: List[GameMove]
    created_at: str

all_games: Dict[str, GameSession] = {} 

active_game_id: Optional[str] = None
game_players: Dict[str, WebSocket] = {} # { "X": ws, "O": ws }
lock = asyncio.Lock() 

def check_winner(board):
    for i in range(3):
        if board[i][0] == board[i][1] == board[i][2] != "": return board[i][0]
        if board[0][i] == board[1][i] == board[2][i] != "": return board[0][i]
    if board[0][0] == board[1][1] == board[2][2] != "": return board[0][0]
    if board[0][2] == board[1][1] == board[2][0] != "": return board[0][2]
    return None

def is_board_full(board):
    return all(cell != "" for row in board for cell in row)

@strawberry.type
class Query:
    @strawberry.field
    def game_history(self) -> List[GameSession]:
        history = [g for g in all_games.values() if g.winner is not None]
        return sorted(history, key=lambda x: x.created_at, reverse=True)

schema = strawberry.Schema(query=Query)
graphql_app = GraphQLRouter(schema)

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(graphql_app, prefix="/graphql")

@app.websocket("/ws/game") 
async def websocket_endpoint(websocket: WebSocket):
    global active_game_id
    
    await websocket.accept()

    async with lock:
        if active_game_id is None or active_game_id not in all_games:
            new_id = str(uuid.uuid4())[:8] 
            active_game_id = new_id
            
            all_games[active_game_id] = GameSession(
                id=active_game_id,
                board=[["", "", ""], ["", "", ""], ["", "", ""]],
                current_player="X",
                winner=None,
                moves=[],
                created_at=datetime.now().isoformat()
            )
            game_players.clear()

        my_role = None
        if "X" not in game_players:
            my_role = "X"
        elif "O" not in game_players:
            my_role = "O"
        else:
            await websocket.send_json({"type": "error", "message": "Игра заполнена"})
            await websocket.close()
            return

        game_players[my_role] = websocket
        
        game = all_games[active_game_id]
        await websocket.send_json({
            "type": "init",
            "role": my_role,
            "board": game.board,
            "current_player": game.current_player,
            "winner": game.winner,
            "game_id": game.id 
        })

    try:
        while True:
            data = await websocket.receive_json()
            
            if data.get("action") == "reset":
                async with lock:
                    new_id = str(uuid.uuid4())[:8]
                    active_game_id = new_id
                    
                    all_games[active_game_id] = GameSession(
                        id=active_game_id,
                        board=[["", "", ""], ["", "", ""], ["", "", ""]],
                        current_player="X",
                        winner=None,
                        moves=[],
                        created_at=datetime.now().isoformat()
                    )
                    
                    update_msg = {
                        "type": "init", 
                        "role": None,   
                    }
                    
                    
                    new_game = all_games[active_game_id]
                    msg = {
                        "type": "update",
                        "board": new_game.board,
                        "current_player": "X",
                        "winner": None
                    }
                    
                    for p_ws in game_players.values():
                        try: await p_ws.send_json(msg)
                        except: pass
                continue

            game = all_games[active_game_id]
            
            if game.winner or game.current_player != my_role: continue 
                
            row, col = data['row'], data['col']
            if game.board[row][col] != "": continue
            
            game.board[row][col] = my_role
            game.moves.append(GameMove(row=row, col=col, player=my_role))
            
            winner = check_winner(game.board)
            if winner:
                game.winner = winner
            elif is_board_full(game.board):
                game.winner = "Draw"
            else:
                game.current_player = "O" if game.current_player == "X" else "X"
            
            update_msg = {
                "type": "update", 
                "board": game.board, 
                "current_player": game.current_player, 
                "winner": game.winner
            }
            
            dead_players = []
            for role, client in game_players.items():
                try: await client.send_json(update_msg)
                except Exception: dead_players.append(role)
            
            for role in dead_players: del game_players[role]
                    
    except WebSocketDisconnect:
        if active_game_id and active_game_id in all_games:  
             for role, ws in list(game_players.items()):
                if ws == websocket: del game_players[role]