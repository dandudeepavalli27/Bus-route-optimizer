import streamlit as st

from src import algorithm_visualizer, ui

net = ui.get_network()
opts = ui.sidebar_settings()
ui.hero("Dijkstra · non-negative weighted graph", "Dijkstra Algorithm Visualizer",
        "Watch the min-priority queue settle the closest unsettled stop and relax its outgoing edges. Weights "
        "are straight-line kilometres between consecutive stops, or median scheduled minutes from stop_times.")
ui.note("The algorithm checks whether travelling through the current node gives a shorter distance to its "
        "neighbouring node. If the new distance is smaller, it updates the tentative distance and pushes the "
        "neighbour into the priority queue. A popped node's distance is final because no edge is negative.")
algorithm_visualizer.render(net, "dijkstra", opts)
