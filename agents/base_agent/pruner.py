import logging

logger = logging.getLogger('base_agent')

def prune_messages(messages, max_tokens):
    """Prune messages to keep token count under the limit.
    
    Strategy:
    1. Always keep the system message (first message)
    2. Always keep the most recent user message
    3. Keep critical file operation tool calls
    4. Keep planning and step instructions
    5. Compress large tool calls instead of removing them
    6. Keep essential context for conversation continuity
    7. Apply more aggressive pruning when token count is extremely high
    
    Args:
        messages (list): The list of messages to prune
        max_tokens (int): Maximum token limit to stay under
        
    Returns:
        list: Pruned message list
    """
    # Fast path: return immediately if messages is empty or under token limit
    if not messages:
        return messages
        
    # Estimate token count based on character count (4 characters ≈ 1 token)
    def estimate_token_count(msgs):
        total_chars = 0
        for msg in msgs:
            if isinstance(msg.get('content'), list):
                for block in msg.get('content', []):
                    if isinstance(block, dict) and 'text' in block:
                        total_chars += len(block.get('text', ''))
                    elif hasattr(block, 'text'):
                        total_chars += len(getattr(block, 'text', ''))
            elif isinstance(msg.get('content'), str):
                total_chars += len(msg.get('content', ''))
        # Each message has a small overhead, and each character is approximately 0.25 tokens
        return int((total_chars * 1.0) + (len(msgs) * 4))
        
    estimated_tokens = estimate_token_count(messages)
    
    # Add a safety margin to prevent hitting the token limit
    # The margin increases as the token count gets higher
    safety_margin = 0
    if estimated_tokens > 150000:  # Very high token count
        safety_margin = 50000      # Apply a large safety margin
        logger.warning(f"Extremely high token count detected: {estimated_tokens}. Applying aggressive pruning with {safety_margin} token safety margin.")
    elif estimated_tokens > 100000:  # High token count
        safety_margin = 25000      # Apply a moderate safety margin
        logger.warning(f"High token limit count detected: {estimated_tokens}. Applying stronger pruning with {safety_margin} token safety margin.")
    elif estimated_tokens > max_tokens:  # Over limit but not extreme
        safety_margin = 12500       # Apply a small safety margin
        logger.warning(f"Moderate token limit count detected: {estimated_tokens}. Applying pruning with {safety_margin} token safety margin.")
    
    effective_max_tokens = max_tokens - safety_margin
    
    if estimated_tokens <= effective_max_tokens:
        return messages

    # Only log when actually pruning to reduce logging overhead    
    logger.info(f"Pruning messages: {estimated_tokens} tokens exceeds {effective_max_tokens} limit (with {safety_margin} safety margin)")
    
    # Initialize result list with system message if present
    pruned_messages = []
    if messages and messages[0].get("role") == "system":
        pruned_messages.append(messages[0])
        working_messages = messages[1:]
    else:
        working_messages = messages.copy()

    # Fast path for finding the most recent user message and first user message
    recent_user_msg = None
    first_user_msg = None
    
    # Find the most recent user message
    for msg in reversed(working_messages):
        if msg.get("role") == "user":
            recent_user_msg = msg
            break
            
    # Find the first user message
    for msg in working_messages:
        if msg.get("role") == "user":
            first_user_msg = msg
            break

    # Track important file operations and tool calls
    file_operations = []
    critical_tool_ids = set()
    critical_msg_indices = set()
    planning_msg_indices = set()  # Track messages containing planning context

    # Single pass to identify critical messages and tool relationships
    tool_use_map = {}  # Maps tool_id to message index
    tool_result_map = {}  # Maps tool_id to message index
    tool_content_map = {}  # Maps tool_id to content for compression

    for i, msg in enumerate(working_messages):
        content = msg.get("content", [])
        # Skip non-list content for efficiency
        if not isinstance(content, list):
            continue
            
        is_critical = False
        is_planning = False
        
        # Check for planning content in text blocks
        if msg.get("role") == "assistant" or msg.get("role") == "user":
            for block in content:
                text = ""
                if isinstance(block, dict) and block.get("type") == "text":
                    text = block.get("text", "")
                elif hasattr(block, "type") and block.type == "text":
                    text = getattr(block, "text", "")
                
                # Check for planning keywords in text
                if text and any(keyword in text.lower() for keyword in [
                    "step 1", "step 2", "step 3", "step 4", "step 5",
                    "follow these steps", "development plan", "implementation plan",
                    "first create", "then implement", "finally add",
                    "schema layer", "odata layer", "ui layer",
                    "task_completed", "validate_and_reload_metadata"
                ]):
                    is_planning = True
                    break
        
        # Mark planning messages for preservation
        if is_planning:
            planning_msg_indices.add(i)
    
        # Process tool uses and results
        if msg.get("role") == "assistant":
            for block in content:
                # Handle dictionary-style blocks (JSON)
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    tool_id = block.get("id")
                    if tool_id:
                        tool_use_map[tool_id] = i
                        tool_name = block.get("name", "")
                        
                        # Store tool content for potential compression
                        tool_content_map[tool_id] = {
                            "name": tool_name,
                            "args": block.get("input", {}),
                            "is_compressed": False
                        }
                        
                        # Mark file operations as critical
                        if any(op in tool_name.lower() for op in ["file", "write", "edit", "create"]):
                            is_critical = True
                            critical_tool_ids.add(tool_id)
                            # Extract file path for summary if available
                            args = block.get("input", {})
                            file_path = args.get("TargetFile", "")
                            if file_path:
                                file_operations.append((tool_name, file_path))
                                
                        # Mark validate_and_reload_metadata and task_completed as critical
                        if tool_name in ["validate_and_reload_metadata", "task_completed"]:
                            is_critical = True
                            critical_tool_ids.add(tool_id)
                # Handle object-style blocks (Anthropic API)
                elif hasattr(block, "type") and block.type == "tool_use":
                    tool_id = getattr(block, "id", None)
                    if tool_id:
                        tool_use_map[tool_id] = i
                        tool_name = getattr(block, "name", "")
                        
                        # Store tool content for potential compression
                        tool_input = getattr(block, "input", {}) if hasattr(block, "input") else {}
                        tool_content_map[tool_id] = {
                            "name": tool_name,
                            "args": tool_input,
                            "is_compressed": False
                        }
                        
                        if hasattr(tool_name, "lower") and any(op in tool_name.lower() for op in ["file", "write", "edit", "create"]):
                            is_critical = True
                            critical_tool_ids.add(tool_id)
                            # Extract file path for summary
                            args = tool_input
                            file_path = getattr(args, "TargetFile", "") if hasattr(args, "TargetFile") else ""
                            if file_path:
                                file_operations.append((tool_name, file_path))
                                
                        # Mark validate_and_reload_metadata and task_completed as critical
                        if tool_name in ["validate_and_reload_metadata", "task_completed"]:
                            is_critical = True
                            critical_tool_ids.add(tool_id)
    
        # Process tool results in any message
        for block in content:
            if isinstance(block, dict) and block.get("type") == "tool_result":
                tool_id = block.get("tool_use_id")
                if tool_id:
                    tool_result_map[tool_id] = i
                    # If this result belongs to a critical tool, mark it as critical
                    if tool_id in critical_tool_ids:
                        is_critical = True
            elif hasattr(block, "type") and block.type == "tool_result":
                tool_id = getattr(block, "tool_use_id", None)
                if tool_id:
                    tool_result_map[tool_id] = i
                    if tool_id in critical_tool_ids:
                        is_critical = True
        
        # Mark critical messages for keeping
        if is_critical:
            critical_msg_indices.add(i)

    # Build the set of indices to keep
    keep_indices = critical_msg_indices.copy()
    
    # Add planning messages to keep_indices
    keep_indices.update(planning_msg_indices)
    logger.info(f"Preserving {len(planning_msg_indices)} planning messages during pruning")
    
    # Determine how many recent context messages to keep based on token count
    # For extremely high token counts, keep fewer context messages
    if estimated_tokens > 150000:  # Very high token count
        recent_context_count = 1    # Only keep the most recent message
    elif estimated_tokens > 100000:  # High token count
        recent_context_count = 2    # Keep the 2 most recent messages
    else:
        recent_context_count = min(3, len(working_messages))  # Default behavior

    # Add recent context messages
    for i in range(len(working_messages) - recent_context_count, len(working_messages)):
        if i >= 0:
            keep_indices.add(i)
    
    # Ensure we keep the most recent user message and first user message
    if recent_user_msg is not None:
        recent_user_idx = working_messages.index(recent_user_msg)
        keep_indices.add(recent_user_idx)
        
    # Ensure we keep the first user message (if different from the most recent)
    if first_user_msg is not None and first_user_msg != recent_user_msg:
        first_user_idx = working_messages.index(first_user_msg)
        keep_indices.add(first_user_idx)

    # For extremely high token counts, only keep critical messages and the most recent ones
    if estimated_tokens > 150000:
        # Calculate how many messages we're keeping
        keep_count = len(keep_indices)
        total_count = len(working_messages)
        
        # If we're still keeping too many messages, be more aggressive
        if keep_count > 10 and keep_count > total_count * 0.2:  # If keeping more than 20% of messages
            # Sort indices and only keep the most recent ones plus critical ones
            sorted_indices = sorted(keep_indices)
            critical_indices = list(critical_msg_indices)
            
            # Keep only the most recent 5 messages plus critical ones
            new_keep_indices = set(sorted_indices[-5:])  # 5 most recent messages
            new_keep_indices.update(critical_indices)    # Add critical messages
            
            # Ensure we keep the most recent user message
            if recent_user_idx is not None:
                new_keep_indices.add(recent_user_idx)
                
            # Ensure we keep the first user message (if different from the most recent)
            if first_user_msg is not None and first_user_msg != recent_user_msg:
                first_user_idx = working_messages.index(first_user_msg)
                new_keep_indices.add(first_user_idx)
                
            keep_indices = new_keep_indices
            logger.warning(f"Applied extra aggressive pruning: keeping only {len(keep_indices)} messages out of {total_count}")

    # Ensure tool use and result pairs stay together
    for tool_id in tool_use_map:
        use_idx = tool_use_map.get(tool_id)
        result_idx = tool_result_map.get(tool_id)
        
        # If either the use or result is kept, keep both to maintain the pair
        if (use_idx is not None and use_idx in keep_indices) or \
            (result_idx is not None and result_idx in keep_indices):
            if use_idx is not None:
                keep_indices.add(use_idx)
            if result_idx is not None:
                keep_indices.add(result_idx)
    
    # Collect pruned tool IDs for tracking
    pruned_tool_ids = set()
    for tool_id in tool_use_map:
        use_idx = tool_use_map.get(tool_id)
        result_idx = tool_result_map.get(tool_id)
        
        # Only consider a tool pruned if both use and result are pruned
        if (use_idx is not None and use_idx not in keep_indices) and \
            (result_idx is None or result_idx not in keep_indices):
            pruned_tool_ids.add(tool_id)
    
    # Register pruned tool IDs with the tool caller
    if pruned_tool_ids and hasattr(self, "tool_caller"):
        self.tool_caller.register_pruned_tool_ids(pruned_tool_ids)

    # Build the final message list
    keep_messages = [working_messages[i] for i in sorted(keep_indices)]
    
    # Create a summary message if we pruned anything
    if len(keep_messages) < len(working_messages):
        pruned_count = len(working_messages) - len(keep_messages)
        summary_text = f"[SUMMARY: {pruned_count} earlier messages were pruned to reduce token usage. \n\n"
        
        # Add development plan reminder
        summary_text += "DEVELOPMENT PLAN REMINDER:\n"
        summary_text += "1. First implement the schema layer (.presentation.ls files)\n"
        summary_text += "2. Then implement the OData layer (.presentation.ts files)\n"
        summary_text += "3. Finally implement the UI layer (.ui.tsx files)\n\n"
        
        # Add task completion guidelines
        summary_text += "IMPORTANT GUIDELINES:\n"
        summary_text += "- Use validate_and_reload_metadata() to validate code before proceeding to the next step\n"
        summary_text += "- NEVER call task_completed() automatically after validation\n"
        summary_text += "- Only call task_completed() at the very end when ALL layers are implemented and validated\n\n"
        
        # Add file operations to the summary if available
        if file_operations:
            summary_text += "Key file operations:\n"
            # Limit to 5 most recent operations to keep summary concise
            for op_name, file_path in file_operations[-5:]:
                summary_text += f"- {op_name}: {file_path}\n"
        
        # Add note about compressed tool calls
        summary_text += "\nNote: Large tool calls have been compressed. Use fetch_code to retrieve file content if needed.\n"
        summary_text += "The conversation continues from here.]"
        
        # Add the summary message
        summary = {
            "role": "assistant",
            "content": [{
                "type": "text",
                "text": summary_text
            }]
        }
        pruned_messages.append(summary)
    
    # Before adding kept messages, compress large tool calls to reduce token usage
    compressed_keep_messages = []
    for msg in keep_messages:
        # Only process assistant messages with tool calls
        if msg.get("role") == "assistant":
            content = msg.get("content", [])
            if not isinstance(content, list):
                compressed_keep_messages.append(msg)
                continue
                
            new_content = []
            for block in content:
                # Process tool_use blocks for compression
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    tool_id = block.get("id")
                    tool_name = block.get("name", "")
                    tool_input = block.get("input", {})
                    
                    # Check if this is a large tool call that could be compressed
                    input_str = str(tool_input)
                    if len(input_str) > 1000 and tool_name not in ["validate_and_reload_metadata", "task_completed"]:
                        # Create a compressed version of the tool call
                        compressed_input = {}
                        
                        # For file operations, keep the file path but compress the content
                        if "file_path" in tool_input:
                            compressed_input["file_path"] = tool_input["file_path"]
                        if "TargetFile" in tool_input:
                            compressed_input["TargetFile"] = tool_input["TargetFile"]
                            
                        # Add a note about compression
                        compressed_block = {
                            "type": "tool_use",
                            "id": tool_id,
                            "name": tool_name,
                            "input": compressed_input
                        }
                        
                        # Add a text note about the compression
                        new_content.append({
                            "type": "text",
                            "text": f"[Compressed tool call: {tool_name}. Use fetch_code to retrieve file content if needed.]"
                        })
                        new_content.append(compressed_block)
                        
                        logger.info(f"Compressed large tool call: {tool_name} (saved ~{len(input_str)} chars)")
                    else:
                        # Keep the original block
                        new_content.append(block)
                elif hasattr(block, "type") and block.type == "tool_use":
                    # Similar handling for object-style blocks
                    tool_id = getattr(block, "id", None)
                    tool_name = getattr(block, "name", "")
                    
                    # Check if this is a large tool call that could be compressed
                    input_str = str(getattr(block, "input", {}))
                    if len(input_str) > 1000 and tool_name not in ["validate_and_reload_metadata", "task_completed"]:
                        # Create a compressed version with just a note
                        new_content.append({
                            "type": "text",
                            "text": f"[Compressed tool call: {tool_name}. Use fetch_code to retrieve file content if needed.]"
                        })
                        
                        # Add a simplified version of the tool call
                        compressed_input = {}
                        if hasattr(block.input, "file_path"):
                            compressed_input["file_path"] = block.input.file_path
                        if hasattr(block.input, "TargetFile"):
                            compressed_input["TargetFile"] = block.input.TargetFile
                            
                        new_content.append({
                            "type": "tool_use",
                            "id": tool_id,
                            "name": tool_name,
                            "input": compressed_input
                        })
                        
                        logger.info(f"Compressed large tool call: {tool_name} (saved ~{len(input_str)} chars)")
                    else:
                        # Keep the original block
                        new_content.append(block)
                else:
                    # Keep other block types unchanged
                    new_content.append(block)
            
            # Update the message with compressed content
            if len(new_content) != len(content):
                msg = msg.copy()
                msg["content"] = new_content
                
        compressed_keep_messages.append(msg)
            
    # Add all kept messages (with compression applied)
    pruned_messages.extend(compressed_keep_messages)

    # Log the results
    new_token_count = self.estimate_token_count(pruned_messages)
    logger.info(f"Pruned to {len(pruned_messages)} messages with ~{new_token_count} tokens (with compression applied)")
    
    # If we're still over the limit after pruning, apply a more aggressive second pass
    if new_token_count > effective_max_tokens:
        logger.warning(f"Still over token limit after pruning ({new_token_count} > {effective_max_tokens}). Applying second pass of pruning.")
        
        # Keep only system message, summary, and the most recent messages
        second_pass_messages = []
        
        # Keep system message if present
        if pruned_messages and pruned_messages[0].get("role") == "system":
            second_pass_messages.append(pruned_messages[0])
        
        # Keep summary message if present (should be the second message)
        if len(pruned_messages) > 1 and "[SUMMARY:" in str(pruned_messages[1].get("content", "")):
            second_pass_messages.append(pruned_messages[1])
        
        # Collect all tool use and result pairs
        tool_pairs = {}
        # Track which tool_use_ids we've seen in each message to avoid duplicates
        processed_tool_ids = set()
        
        # First pass: collect all tool use blocks
        for i, msg in enumerate(pruned_messages):
            content = msg.get("content", [])
            if not isinstance(content, list):
                continue
            
            for block in content:
                # Check for tool_use blocks
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    tool_id = block.get("id")
                    if tool_id:
                        if tool_id not in tool_pairs:
                            tool_pairs[tool_id] = {"use_msg": None, "use_block": None, "result_msg": None, "result_block": None}
                        tool_pairs[tool_id]["use_msg"] = msg
                        tool_pairs[tool_id]["use_block"] = block
                elif hasattr(block, "type") and block.type == "tool_use":
                    tool_id = getattr(block, "id", None)
                    if tool_id:
                        if tool_id not in tool_pairs:
                            tool_pairs[tool_id] = {"use_msg": None, "use_block": None, "result_msg": None, "result_block": None}
                        tool_pairs[tool_id]["use_msg"] = msg
                        tool_pairs[tool_id]["use_block"] = block
        
        # Simpler approach: identify message pairs that need to be kept together
        # First, identify all tool_use blocks
        tool_use_blocks = {}
        for i, msg in enumerate(pruned_messages):
            content = msg.get("content", [])
            if not isinstance(content, list):
                continue
            
            for j, block in enumerate(content):
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    tool_id = block.get("id")
                    if tool_id:
                        tool_use_blocks[tool_id] = {"msg_index": i, "msg": msg}
                elif hasattr(block, "type") and block.type == "tool_use":
                    tool_id = getattr(block, "id", None)
                    if tool_id:
                        tool_use_blocks[tool_id] = {"msg_index": i, "msg": msg}
        
        # Identify all tool_result blocks
        tool_result_blocks = {}
        for i, msg in enumerate(pruned_messages):
            content = msg.get("content", [])
            if not isinstance(content, list):
                continue
            
            for block in content:
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    tool_id = block.get("tool_use_id")
                    if tool_id:
                        if tool_id not in tool_result_blocks:
                            tool_result_blocks[tool_id] = []
                        tool_result_blocks[tool_id].append({"msg_index": i, "msg": msg})
                elif hasattr(block, "type") and block.type == "tool_result":
                    tool_id = getattr(block, "tool_use_id", None)
                    if tool_id:
                        if tool_id not in tool_result_blocks:
                            tool_result_blocks[tool_id] = []
                        tool_result_blocks[tool_id].append({"msg_index": i, "msg": msg})
        
        # Create a new list of messages that ensures proper tool_use/tool_result relationships
        # We'll build a new list from scratch rather than trying to modify the existing one
        new_pruned_messages = []
        messages_to_keep = set()
        
        # First, identify all messages that contain system prompts or user messages
        for i, msg in enumerate(pruned_messages):
            if msg.get("role") in ["system", "user"]:
                messages_to_keep.add(i)
        
        # Next, for each tool_use, keep both the tool_use message and its corresponding tool_result message
        # (if it exists and comes after the tool_use)
        for tool_id, tool_use in tool_use_blocks.items():
            # Always keep the message with the tool_use
            messages_to_keep.add(tool_use["msg_index"])
            
            # If there's a corresponding tool_result, keep the most recent one that comes after the tool_use
            if tool_id in tool_result_blocks:
                valid_results = [r for r in tool_result_blocks[tool_id] if r["msg_index"] > tool_use["msg_index"]]
                if valid_results:
                    # Sort by message index and keep the most recent one
                    most_recent = sorted(valid_results, key=lambda x: x["msg_index"], reverse=True)[0]
                    messages_to_keep.add(most_recent["msg_index"])
                else:
                    # No valid tool_result found, register as pruned
                    pruned_tool_ids.add(tool_id)
            else:
                # No tool_result found at all, register as pruned
                pruned_tool_ids.add(tool_id)
        
        # Now build our new list of messages, keeping only those we've marked to keep
        for i, msg in enumerate(pruned_messages):
            if i in messages_to_keep:
                # Clean up any tool_result blocks that don't have corresponding tool_use blocks
                content = msg.get("content", [])
                if isinstance(content, list):
                    new_content = []
                    for block in content:
                        keep_block = True
                        
                        # Check if this is a tool_result block
                        if isinstance(block, dict) and block.get("type") == "tool_result":
                            tool_id = block.get("tool_use_id")
                            # Only keep if the corresponding tool_use is also being kept
                            if tool_id and tool_id not in tool_use_blocks:
                                keep_block = False
                        elif hasattr(block, "type") and block.type == "tool_result":
                            tool_id = getattr(block, "tool_use_id", None)
                            # Only keep if the corresponding tool_use is also being kept
                            if tool_id and tool_id not in tool_use_blocks:
                                keep_block = False
                        
                        if keep_block:
                            new_content.append(block)
                    
                    # Update the message content
                    if len(new_content) != len(content):
                        logger.warning(f"Removed {len(content) - len(new_content)} invalid tool_result blocks from message {i}")
                        msg["content"] = new_content
                
                new_pruned_messages.append(msg)
        
        # Replace our pruned_messages list with the new one
        pruned_messages = new_pruned_messages
        
        # Keep only the most recent user message and complete tool pairs
        recent_user = None
        recent_assistant = None
        
        # Find most recent user message
        for msg in reversed(pruned_messages):
            if msg.get("role") == "user" and recent_user is None:
                recent_user = msg
                break
        
        # Find most recent assistant message that isn't a tool result
        for msg in reversed(pruned_messages):
            if msg.get("role") == "assistant" and recent_assistant is None:
                # Check if this message doesn't contain only tool results
                content = msg.get("content", [])
                has_non_tool_content = False
                
                if isinstance(content, list):
                    for block in content:
                        if isinstance(block, dict) and block.get("type") == "text":
                            has_non_tool_content = True
                            break
                        elif hasattr(block, "type") and block.type == "text":
                            has_non_tool_content = True
                            break
                
                if has_non_tool_content:
                    recent_assistant = msg
                    break
        
        # Find the most recent complete tool pair (if any)
        latest_complete_pair = None
        latest_index = -1
        
        for tool_id, pair in tool_pairs.items():
            if pair["use_msg"] and pair["result_msg"]:
                use_idx = pruned_messages.index(pair["use_msg"])
                if use_idx > latest_index:
                    latest_index = use_idx
                    latest_complete_pair = pair
        
        # Add messages in the correct order
        if recent_assistant is not None:
            second_pass_messages.append(recent_assistant)
            
        if latest_complete_pair:
            # Make sure we only include one tool_result for each tool_use
            use_msg = latest_complete_pair["use_msg"]
            result_msg = latest_complete_pair["result_msg"]
            
            # Add the use message if it's not already included
            if use_msg not in second_pass_messages:
                second_pass_messages.append(use_msg)
            
            # Add the result message if it's not already included
            if result_msg not in second_pass_messages:
                second_pass_messages.append(result_msg)
            
        if recent_user is not None:
            second_pass_messages.append(recent_user)
        
        # Log the results of the second pass
        final_token_count = self.estimate_token_count(second_pass_messages)
        logger.warning(f"Second pass pruning: reduced to {len(second_pass_messages)} messages with ~{final_token_count} tokens")
        
        return second_pass_messages
    
    return pruned_messages