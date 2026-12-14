import streamlit as st

from src import algorithm_visualizer, ui

net = ui.get_network()
opts = ui.sidebar_settings()
ui.hero("Breadth-First Search · unweighted graph", "BFS Algorithm Visualizer",
        "Watch BFS expand level by level from the source on the real Mumbai network. Every frame is a state "
        "recorded during the actual run: the dequeued node, the FIFO queue and the edges examined.")
ui.note("<b>Objective:</b> fewest graph edges (stop-to-stop hops). BFS ignores distance and time, and it does "
        "not minimise bus transfers. Because nodes are explored in order of their level, the first time the "
        "destination is discovered it is at the smallest possible level.")
algorithm_visualizer.render(net, "bfs", opts)
