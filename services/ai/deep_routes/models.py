"""Deep road-graph and ordered-route models, with no optional graph framework."""

import torch
from torch import nn


class EdgeGNN(nn.Module):
    """Two rounds of directed edge-to-edge message passing, then edge outcomes."""

    def __init__(self, input_size: int, hidden: int = 64):
        super().__init__()
        self.input = nn.Sequential(nn.Linear(input_size, hidden), nn.ReLU())
        self.self_layers = nn.ModuleList(nn.Linear(hidden, hidden) for _ in range(2))
        self.neighbor_layers = nn.ModuleList(nn.Linear(hidden, hidden) for _ in range(2))
        self.out = nn.Sequential(nn.Linear(hidden, 32), nn.ReLU(), nn.Linear(32, 2))

    def forward(self, edge_features: torch.Tensor, adjacency: torch.Tensor) -> torch.Tensor:
        # edge_features: batch x directed_edges x features; adjacency: edges x edges.
        hidden = self.input(edge_features)
        for own, neighbor in zip(self.self_layers, self.neighbor_layers):
            hidden = torch.relu(own(hidden) + neighbor(torch.matmul(adjacency, hidden)))
        return self.out(hidden)


class RouteLSTM(nn.Module):
    """Score a path from its ordered legs plus the user's preference vector."""

    def __init__(self, input_size: int, context_size: int = 3, hidden: int = 64):
        super().__init__()
        self.lstm = nn.LSTM(input_size, hidden, num_layers=2, batch_first=True,
                            dropout=0.15)
        self.attention = nn.Linear(hidden, 1)
        self.score = nn.Sequential(nn.Linear(hidden * 2 + context_size + 2, 64), nn.ReLU(),
                                   nn.Linear(64, 1))

    def forward(self, sequence: torch.Tensor, lengths: torch.Tensor,
                context: torch.Tensor) -> torch.Tensor:
        batch, choices, steps, features = sequence.shape
        flat = sequence.reshape(batch * choices, steps, features)
        sizes = lengths.reshape(-1).cpu()
        packed = nn.utils.rnn.pack_padded_sequence(flat, sizes, batch_first=True,
                                                    enforce_sorted=False)
        encoded, state = self.lstm(packed)
        hidden = state[0] if isinstance(state, tuple) else state
        encoded, _ = nn.utils.rnn.pad_packed_sequence(encoded, batch_first=True,
                                                       total_length=steps)
        mask = torch.arange(steps, device=flat.device)[None, :] >= sizes.to(flat.device)[:, None]
        attention = self.attention(encoded).squeeze(-1).masked_fill(mask, -1e9).softmax(dim=1)
        pooled = torch.sum(encoded * attention[:, :, None], dim=1)
        # Known predicted time and energy totals remain explicit; attention
        # retains the short detour segment amid otherwise shared road legs.
        totals = torch.stack((flat[:, :, 0].sum(dim=1), flat[:, :, 1].sum(dim=1)), dim=-1)
        repeated = context[:, None, :].expand(-1, choices, -1).reshape(batch * choices, -1)
        return self.score(torch.cat((hidden[-1], pooled, totals, repeated), dim=-1)).reshape(batch, choices)


class RouteGRU(RouteLSTM):
    """Same route attention and scoring head with a GRU sequence encoder."""

    def __init__(self, input_size: int, context_size: int = 3, hidden: int = 64):
        super().__init__(input_size, context_size, hidden)
        self.lstm = nn.GRU(input_size, hidden, num_layers=2, batch_first=True,
                           dropout=0.15)
