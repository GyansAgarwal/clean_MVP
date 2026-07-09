# File: graph/graph_visualizer.py
# Purpose: Generate graph.html visualization using pyvis fallback HTML.
import logging
import config, json, traceback
log=logging.getLogger(__name__)
class GraphVisualizer:
    async def render(self, graph:dict, name='graph.html'):
        path=config.WORKSPACE_DIR/'visualizations'/name
        path.parent.mkdir(parents=True, exist_ok=True)
        
        try:
            # Fix 6: Defensive coding - handle empty graph
            if not graph or (not graph.get('entities') and not graph.get('relationships')):
                log.warning("GraphVisualizer.render: Attempted to render an empty graph. Creating fallback HTML.")
                error_html_name = f'{name.replace(".html", "")}_empty_graph_error.html'
                error_path = config.WORKSPACE_DIR / 'visualizations' / error_html_name
                error_path.write_text('<html><body><h3>Graph visualization unavailable: Empty graph provided.</h3></body></html>', encoding='utf-8')
                return error_path

            log.info("GraphVisualizer.render: Graph data received. Entities: %d, Relationships: %d", len(graph.get('entities', [])), len(graph.get('relationships', [])))
            for i, entity in enumerate(graph.get('entities', [])): 
                if i < 20: log.info("  Entity %d: %s", i, entity)
            for i, rel in enumerate(graph.get('relationships', [])): 
                if i < 20: log.info("  Relationship %d: %s", i, rel)

            # Mutable copy of entities to add auto-generated nodes
            current_entities = list(graph.get('entities', []))
            known_nodes_set = { (n.get('canonical_name') or n.get('name')).strip() for n in current_entities if (n.get('canonical_name') or n.get('name')) }
            
            # Auto-create missing nodes
            new_nodes_created = False
            for r in graph.get('relationships', []):
                source_name = (r.get('source') or '').strip()
                target_name = (r.get('target') or '').strip()

                if source_name and source_name not in known_nodes_set:
                    log.info("GraphVisualizer: Auto-creating missing source node '%s'", source_name)
                    current_entities.append({
                        'name': source_name,
                        'canonical_name': source_name,
                        'type': 'AUTO_GENERATED',
                        'description': 'Auto-generated node from relationship source'
                    })
                    known_nodes_set.add(source_name)
                    new_nodes_created = True

                if target_name and target_name not in known_nodes_set:
                    log.info("GraphVisualizer: Auto-creating missing target node '%s'", target_name)
                    current_entities.append({
                        'name': target_name,
                        'canonical_name': target_name,
                        'type': 'AUTO_GENERATED',
                        'description': 'Auto-generated node from relationship target'
                    })
                    known_nodes_set.add(target_name)
                    new_nodes_created = True
            
            if new_nodes_created:
                log.info("GraphVisualizer: Added %d auto-generated nodes.", len(current_entities) - len(graph.get('entities', [])))

            from pyvis.network import Network
            net=Network(height='650px', width='100%', directed=True, notebook=False, heading='', cdn_resources='in_line')
            options = {
                "physics": {
                    "enabled": True
                },
                "events": {
                    "click": '''function(params) {
                        if (params.nodes.length > 0) {
                            var nodeId = params.nodes[0];
                            var node = this.body.data.nodes.get(nodeId);
                            alert("Node Clicked!\nID: " + node.id + "\nLabel: " + node.label + "\nTitle: " + node.title);
                        }
                    }'''
                }
            }
            net.set_options(json.dumps(options))



            node_colors = {'default': '#97C2FC', 'person': '#FFC291', 'organization': '#AEC6CF', 'location': '#77DD77', 'event': '#FDFD96', 'document': '#B39EB5', 'auto_generated': '#FFB3BA'} # Added auto_generated color
            edge_colors = {'default': '#CCCCCC', 'HAS_RELATIONSHIP': '#FF6961', 'LOCATED_IN': '#77DD77', 'PART_OF': '#AEC6CF'}
            
            final_known_nodes = set() # Keep track of nodes added to pyvis network

            for n in current_entities:
                node_id = (n.get('canonical_name') or n.get('name')).strip()
                if not node_id: # Fix 6: Skip if no valid node_id can be determined
                    log.warning("GraphVisualizer: Skipping entity due to missing name/canonical_name: %s", n)
                    continue
                node_label = (n.get('canonical_name') or n.get('name')).strip()
                node_title = str(n)
                node_type = n.get('type', n.get('entity_type', 'default')).lower()
                color = node_colors.get(node_type, node_colors['default'])
                shape = 'dot' if node_type in ['person', 'organization'] else 'box' # Example shapes
                net.add_node(node_id, label=node_label, title=node_title, color=color, shape=shape)
                final_known_nodes.add(node_id)
            
            for r in graph.get('relationships',[]):
                edge_source = (r.get('source') or '').strip()
                edge_target = (r.get('target') or '').strip()
                
                if not edge_source: # Fix 6: Skip if source is missing
                    log.warning("GraphVisualizer: Skipping relationship due to missing source: %s", r)
                    continue
                if not edge_target: # Fix 6: Skip if target is missing
                    log.warning("GraphVisualizer: Skipping relationship due to missing target: %s", r)
                    continue

                if edge_source not in final_known_nodes:
                    log.error("GraphVisualizer: Skipping relationship %s -> %s due to non-existent source node '%s'", edge_source, edge_target, edge_source)
                    continue
                if edge_target not in final_known_nodes:
                    log.error("GraphVisualizer: Skipping relationship %s -> %s due to non-existent target node '%s'", edge_source, edge_target, edge_target)
                    continue

                edge_label = r.get('type') or r.get('relationship_type')
                edge_type = (r.get('type') or r.get('relationship_type', 'default')).upper()
                color = edge_colors.get(edge_type, edge_colors['default'])
                net.add_edge(edge_source, edge_target, label=edge_label, color=color, width=2)
                log.info("PyVis nodes count=%d", len(net.nodes))
                log.info("PyVis edges count=%d", len(net.edges))

                if len(net.nodes) > 0:
                 log.info("First node=%s", net.nodes[0])

                if len(net.edges) > 0:
                 log.info("First edge=%s", net.edges[0])
            
            # Fix 2: PyVis Unicode Encoding Failure & Fix 7: Logging
            html = net.generate_html()
            with open(path, "w", encoding="utf-8") as f:
                f.write(html)
            
            log.info("GraphVisualizer: Successfully generated HTML graph at %s (size: %d bytes)", path, len(html))
            return path

        except Exception as e: # Fix 4: Broader exception handling
            tb_str = traceback.format_exc() # Fix 4: Get traceback
            log.error('graph_visualizer.render error=%s, traceback=%s', e, tb_str) # Fix 7: Log traceback
            
            # Create an error HTML file to return a valid path
            error_html_name = f'{name.replace(".html", "")}_error.html'
            error_path = config.WORKSPACE_DIR / 'visualizations' / error_html_name
            
            # Fix 4: Include exception type, message, and traceback in fallback HTML
            error_content = f'''
            <html>
            <head><title>Graph Visualization Error</title></head>
            <body>
                <h3>Graph visualization unavailable due to an error:</h3>
                <p><strong>Exception Type:</strong> {type(e).__name__}</p>
                <p><strong>Error Message:</strong> {e}</p>
                <p><strong>Traceback:</strong></p>
                <pre>{tb_str}</pre>
                <p>Please check the terminal logs for more details.</p>
            </body>
            </html>
            '''
            error_path.write_text(error_content, encoding='utf-8') # Fix 2: Ensure UTF-8 encoding
            return error_path
