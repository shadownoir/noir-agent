// Progress JavaScript for BaseCode Agent

document.addEventListener('DOMContentLoaded', function() {
    const progressElement = document.getElementById('progress');
    const refreshButton = document.getElementById('refresh-btn');
    const showInputButton = document.getElementById('show-input-btn');
    const userInputContainer = document.getElementById('user-input-container');
    const additionalInputForm = document.getElementById('additional-input-form');
    const progressContainer = document.querySelector('.progress-container');
    
    // Track the start time of the task and previous content length to detect new events
    let taskStartTime = new Date();
    let taskEndTime = null;
    let previousContentLength = 0;
    let eventTimestamps = {}; // Store timestamps for each event
    let isTaskCompleted = false; // Flag to track if task is completed
    let durationUpdateInterval = null; // Interval for updating duration
    let tokenStatsInterval = null; // Interval for updating token statistics
    
    // Add a loading indicator
    const loadingIndicator = document.createElement('div');
    loadingIndicator.className = 'loading-indicator card';
    loadingIndicator.style.padding = '20px';
    loadingIndicator.style.textAlign = 'center';
    loadingIndicator.innerHTML = `
        <div class="loading-spinner">
            <div class="agent-brain"></div>
        </div>
        <div class="loading-text">Developing plan for task...</div>
    `;
    progressContainer.appendChild(loadingIndicator);
    
    // Function to enhance the display of tool outputs and LLM responses
    function enhanceProgressDisplay(htmlContent) {
        // Remove iteration information
        let enhancedContent = htmlContent.replace(/Iteration \d+\/\d+/g, '');
        
        // Remove loading indicator once we have content
        if (enhancedContent.trim() !== '') {
            const existingIndicator = document.querySelector('.loading-indicator');
            if (existingIndicator) {
                existingIndicator.remove();
            }
        }
        
        // Highlight file creation and modification events
        enhancedContent = enhancedContent.replace(
            /Creating file ([^\s<]+)/g, 
            '<div class="file-event file-creation"><i class="fas fa-file-plus"></i> Creating file <span class="file-path">$1</span></div>'
        );
        
        enhancedContent = enhancedContent.replace(
            /Editing file ([^\s<]+)/g, 
            '<div class="file-event file-edit"><i class="fas fa-file-edit"></i> Editing file <span class="file-path">$1</span></div>'
        );
        
        // If this is new content, record the current time for new events
        const now = new Date();
        if (htmlContent.length > previousContentLength) {
            // Find all new events that don't have timestamps yet
            const contentDiff = htmlContent.substring(previousContentLength);
            // Use regex to find all tool outputs and responses in the new content
            const toolOutputMatches = [...contentDiff.matchAll(/<strong>Tool Output \(([^)]+)\):<\/strong>/g)];
            const toolCallMatches = [...contentDiff.matchAll(/<strong>Tool Call \(([^)]+)\):<\/strong>/g)];
            const responseMatches = [...contentDiff.matchAll(/<strong>(Brain|LLM Response)([^:]*):<\/strong>/g)];
            
            // Record timestamps for all new events
            [...toolOutputMatches, ...toolCallMatches, ...responseMatches].forEach((match, index) => {
                const eventId = match[0] + '_' + now.getTime() + '_' + index;
                if (!eventTimestamps[eventId]) {
                    eventTimestamps[eventId] = now;
                }
            });
            
            previousContentLength = htmlContent.length;
        }
        
        // Look for task completion message in the content and mark as completed
        if (!isTaskCompleted && (enhancedContent.includes('Task completed successfully. All code generation and validation steps have been finalized.') ||
            enhancedContent.includes('COMPLETE'))) {
            markTaskAsCompleted();
        }
        
        // Process tool outputs
        enhancedContent = enhancedContent.replace(
            /<strong>Tool Output \(([^)]+)\):<\/strong>\n<pre>([\s\S]*?)<\/pre>/g, 
            function(match, toolName, toolOutput) {
                const now = new Date();
                const eventId = match.substring(0, 50) + '_' + toolName;
                
                // If this is a new event, record its timestamp
                if (!eventTimestamps[eventId]) {
                    eventTimestamps[eventId] = now;
                }
                
                // Calculate elapsed time since task start
                const elapsedMs = eventTimestamps[eventId] - taskStartTime;
                const elapsedSec = Math.floor(elapsedMs / 1000);
                const minutes = Math.floor(elapsedSec / 60);
                const seconds = elapsedSec % 60;
                const elapsedTime = `+${minutes}m ${seconds}s`;
                
                // Check if this is a file creation or editing operation
                let toolIcon = 'fas fa-wrench';
                let toolClass = 'tool-box';
                
                if (toolName.includes('write_to_file') || toolName.includes('create_file')) {
                    toolIcon = 'fas fa-file-plus';
                    toolClass = 'tool-box file-creation-box';
                } else if (toolName.includes('replace_file_content') || toolName.includes('edit_file')) {
                    toolIcon = 'fas fa-file-edit';
                    toolClass = 'tool-box file-edit-box';
                }
                
                return `
                <div class="${toolClass}">
                    <div class="tool-header">
                        <span><i class="${toolIcon} tool-icon"></i> Tool Output: ${toolName}</span>
                        <span class="timestamp">${elapsedTime}</span>
                    </div>
                    <div class="tool-content">
                        <pre>${formatToolOutput(toolOutput)}</pre>
                    </div>
                </div>
                `;
            }
        );
        
        // Process Claude 3.5 Haiku tool calls
        enhancedContent = enhancedContent.replace(
            /<div class='haiku-tool-call'><strong>Using Claude 3\.5 Haiku for tool calls<\/strong><\/div>\n<div class='tool-call-response'><strong>Tool Call with claude-3-5-haiku-20241022:<\/strong>([\s\S]*?)<\/div>/g,
            function(match, toolCallContent) {
                const now = new Date();
                const eventId = 'haiku_tool_call_' + now.getTime();
                
                // Record timestamp for this event
                if (!eventTimestamps[eventId]) {
                    eventTimestamps[eventId] = now;
                }
                
                // Calculate elapsed time since task start
                const elapsedMs = eventTimestamps[eventId] - taskStartTime;
                const elapsedSec = Math.floor(elapsedMs / 1000);
                const minutes = Math.floor(elapsedSec / 60);
                const seconds = elapsedSec % 60;
                const elapsedTime = `+${minutes}m ${seconds}s`;
                
                return `
                <div class="haiku-tool-box">
                    <div class="haiku-tool-header">
                        <span class="haiku-tool-icon"><i class="fas fa-bolt"></i></span>
                        Claude 3.5 Haiku Tool Call
                        <span class="timestamp">${elapsedTime}</span>
                    </div>
                    <div class="haiku-tool-content">
                        ${toolCallContent}
                    </div>
                </div>`;
            }
        );
        
        // Process tool calls (similar to tool outputs)
        enhancedContent = enhancedContent.replace(
            /<strong>Tool Call \(([^)]+)\):<\/strong>\n<pre>([\s\S]*?)<\/pre>/g, 
            function(match, toolName, toolCall) {
                const now = new Date();
                const eventId = match.substring(0, 50) + '_' + toolName;
                
                // If this is a new event, record its timestamp
                if (!eventTimestamps[eventId]) {
                    eventTimestamps[eventId] = now;
                }
                
                // Calculate elapsed time since task start
                const elapsedMs = eventTimestamps[eventId] - taskStartTime;
                const elapsedSec = Math.floor(elapsedMs / 1000);
                const minutes = Math.floor(elapsedSec / 60);
                const seconds = elapsedSec % 60;
                const elapsedTime = `+${minutes}m ${seconds}s`;
                
                return `
                <div class="tool-box">
                    <div class="tool-header">
                        <span class="tool-icon"><i class="fas fa-terminal"></i></span>
                        Tool Call: ${toolName}
                        <span class="timestamp">${elapsedTime}</span>
                    </div>
                    <div class="tool-content">
                        <pre>${formatToolOutput(toolCall)}</pre>
                    </div>
                </div>`;
            }
        );
        
        // Process LLM responses
        enhancedContent = enhancedContent.replace(
            /<strong>(Brain|LLM Response)([^:]*)?:<\/strong>\n<p>([\s\S]*?)<\/p>/g,
            function(match, responseType, responseSubtype, responseContent) {
                const now = new Date();
                const eventId = match.substring(0, 50) + (responseSubtype || '');
                
                // If this is a new event, record its timestamp
                if (!eventTimestamps[eventId]) {
                    eventTimestamps[eventId] = now;
                }
                
                // Calculate elapsed time since task start
                const elapsedMs = eventTimestamps[eventId] - taskStartTime;
                const elapsedSec = Math.floor(elapsedMs / 1000);
                const minutes = Math.floor(elapsedSec / 60);
                const seconds = elapsedSec % 60;
                const elapsedTime = `+${minutes}m ${seconds}s`;
                
                const displayType = responseType === 'LLM Response' ? 'AI Response' : responseType;
                
                return `
                <div class="llm-response">
                    <div class="llm-header">
                        <span class="llm-icon"><i class="fas fa-brain"></i></span>
                        ${displayType}${responseSubtype || ''}
                        <span class="timestamp">${elapsedTime}</span>
                    </div>
                    <div class="llm-content">
                        ${responseContent}
                    </div>
                </div>`;
            }
        );
        
        // Process code blocks within LLM responses
        enhancedContent = enhancedContent.replace(
            /<div class="llm-content">([\s\S]*?)<pre>([\s\S]*?)<\/pre>([\s\S]*?)<\/div>/g,
            function(match, beforeCode, codeContent, afterCode) {
                return `
                <div class="llm-content">
                    ${beforeCode}
                    <div class="code-block">
                        <pre>${codeContent}</pre>
                    </div>
                    ${afterCode}
                </div>`;
            }
        );
        
        // Style task completed message
        enhancedContent = enhancedContent.replace(
            /Task completed/g,
            `<div class="task-completed"><span class="task-completed-icon"><i class="fas fa-check-circle"></i></span> Task completed successfully</div>`
        );
        
        return enhancedContent;
    }

    // Helper function to format tool output for better readability
    function formatToolOutput(output) {
        // Escape HTML
        let formattedOutput = output.replace(/&/g, '&amp;')
                                   .replace(/</g, '&lt;')
                                   .replace(/>/g, '&gt;')
                                   .replace(/"/g, '&quot;')
                                   .replace(/'/g, '&#039;');
        
        // Check for task completion message
        if (!isTaskCompleted && formattedOutput.includes('Task completed successfully. All code generation and validation steps have been finalized.')) {
            // Mark this output as a completion message
            formattedOutput = formattedOutput.replace(
                /(Task completed successfully\. All code generation and validation steps have been finalized\.)/,
                '<span class="task-complete-message">$1</span>'
            );
            
            // Signal task completion
            setTimeout(() => {
                markTaskAsCompleted();
            }, 100);
        }
        
        // Highlight file paths
        formattedOutput = formattedOutput.replace(
            /([\/\\w\-\.]+\.(ui\.tsx|presentation\.ts|presentation\.ls|streamlit\.py|ui\.ts|py|ts|md|json))/g,
            '<span class="file-path">$1</span>'
        );
        
        // Highlight success messages
        formattedOutput = formattedOutput.replace(
            /(success|OK|Successfully uploaded all changes|created file|updated file|modified|completed|Metadata reloaded successfully|upload done|Successfully uploaded all changes|Metadata reloaded successfully)/gi,
            '<span class="s-green-text">$1</span>'
        );

        formattedOutput = formattedOutput.replace(
            /(error|failed|failed to|Failed to compile TypeScript code|cannot be used|Diagnostics|cannot|Expecting|is not assignable to|is missing|errors|error_files|does not exist|Did you mean)/gi,
            '<span class="e-red-text">$1</span>'
        );
        
        return formattedOutput;
    }
    
    // Function to format date and time
    function formatDateTime(date) {
        const options = { 
            year: 'numeric', 
            month: 'short', 
            day: 'numeric', 
            hour: '2-digit', 
            minute: '2-digit', 
            second: '2-digit',
            hour12: true
        };
        return new Date(date).toLocaleString('en-US', options);
    }

    // Function to update duration
    function updateDuration() {
        const now = taskEndTime || new Date();
        const duration = now - taskStartTime;
        
        // Calculate hours, minutes, and seconds
        const hours = Math.floor(duration / (1000 * 60 * 60));
        const minutes = Math.floor((duration % (1000 * 60 * 60)) / (1000 * 60));
        const seconds = Math.floor((duration % (1000 * 60)) / 1000);
        
        // Format the duration string
        let durationStr = '';
        if (hours > 0) {
            durationStr += `${hours}h `;
        }
        if (minutes > 0 || hours > 0) {
            durationStr += `${minutes}m `;
        }
        durationStr += `${seconds}s`;
        
        document.getElementById('duration').textContent = durationStr;
    }
    
    // Token limit constants
    const TOKEN_LIMIT = 200000; // Set your actual token limit here
    
    // Function to fetch and update token statistics
    function updateTokenStats() {
        fetch('/token_stats')
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    const stats = data.stats;
                    
                    // Format numbers with commas
                    function formatNumber(num) {
                        return num.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ",");
                    }
                    
                    // Format currency with 4 decimal places
                    function formatCurrency(amount) {
                        return '$' + amount.toFixed(4);
                    }
                    
                    // Update current conversation tokens
                    document.getElementById('current-input-tokens').textContent = formatNumber(stats.current_input_tokens || 0);
                    document.getElementById('current-output-tokens').textContent = formatNumber(stats.current_output_tokens || 0);
                    document.getElementById('current-total-tokens').textContent = formatNumber((stats.current_input_tokens || 0) + (stats.current_output_tokens || 0));
                    
                    // Update total tokens
                    document.getElementById('input-tokens').textContent = formatNumber(stats.input_tokens || 0);
                    document.getElementById('output-tokens').textContent = formatNumber(stats.output_tokens || 0);
                    document.getElementById('total-tokens').textContent = formatNumber((stats.input_tokens || 0) + (stats.output_tokens || 0));
                    
                    // Update cache stats
                    document.getElementById('total-requests').textContent = formatNumber(stats.total_requests || 0);
                    document.getElementById('cache-hits').textContent = formatNumber(stats.cache_hits || 0);
                    
                    // Calculate and display cache hit rate
                    let hitRate = 0;
                    if (stats.total_requests > 0) {
                        hitRate = Math.round((stats.cache_hits / stats.total_requests) * 100);
                    }
                    document.getElementById('cache-hit-rate').textContent = hitRate + '%';
                    
                    // Update model information
                    document.getElementById('current-model').textContent = stats.current_model || '-';
                    
                    // Update token limit progress bar
                    const tokenLimit = TOKEN_LIMIT;
                    const currentTokens = (stats.current_input_tokens || 0) + (stats.current_output_tokens || 0);
                    const percentage = Math.min(Math.round((currentTokens / tokenLimit) * 100), 100);
                    
                    const progressBar = document.getElementById('token-progress-bar');
                    progressBar.style.width = percentage + '%';
                    document.getElementById('token-limit-percentage').textContent = percentage + '%';
                    
                    // Change color based on usage
                    if (percentage > 90) {
                        progressBar.style.backgroundColor = '#ff4d4d'; // Red for high usage
                    } else if (percentage > 70) {
                        progressBar.style.backgroundColor = '#ffaa33'; // Orange for medium-high usage
                    } else if (percentage > 50) {
                        progressBar.style.backgroundColor = '#ffcc00'; // Yellow for medium usage
                    } else {
                        progressBar.style.backgroundColor = '#4caf50'; // Green for low usage
                    }
                    
                    // Update cost information if available
                    if (stats.cost) {
                        // Check if cost elements exist, create them if they don't
                        const costSection = document.querySelector('.cost-section');
                        if (!costSection) {
                            // Create cost section
                            const tokenInfo = document.querySelector('.token-info');
                            const newCostSection = document.createElement('div');
                            newCostSection.className = 'token-section cost-section';
                            newCostSection.innerHTML = `
                                <h4>Estimated Cost</h4>
                                <div class="token-item">
                                    <span class="token-label">Current:</span>
                                    <span class="token-value" id="current-cost">$0.0000</span>
                                </div>
                                <div class="token-item">
                                    <span class="token-label">Total:</span>
                                    <span class="token-value" id="total-cost">$0.0000</span>
                                </div>
                            `;
                            
                            // Insert before the model info
                            const modelInfo = document.querySelector('.token-item.full-width');
                            if (modelInfo && modelInfo.parentNode) {
                                modelInfo.parentNode.insertBefore(newCostSection, modelInfo);
                            } else {
                                tokenInfo.appendChild(newCostSection);
                            }
                        }
                        
                        // Update cost values
                        const currentCostElement = document.getElementById('current-cost');
                        const totalCostElement = document.getElementById('total-cost');
                        
                        if (currentCostElement && totalCostElement) {
                            currentCostElement.textContent = formatCurrency(stats.cost.current_total_cost || 0);
                            totalCostElement.textContent = formatCurrency(stats.cost.total_cost || 0);
                            
                            // Add tooltip with detailed breakdown
                            currentCostElement.title = `Input: ${formatCurrency(stats.cost.current_input_cost || 0)}, Output: ${formatCurrency(stats.cost.current_output_cost || 0)}`;
                            totalCostElement.title = `Input: ${formatCurrency(stats.cost.input_cost || 0)}, Output: ${formatCurrency(stats.cost.output_cost || 0)}`;
                        }
                    }
                }
            })
            .catch(error => console.error('Error fetching token stats:', error));
    }

    // Function to mark task as completed
    function markTaskAsCompleted() {
        if (isTaskCompleted) return; // Prevent multiple executions
        
        isTaskCompleted = true;
        
        // Set and display the end time
        taskEndTime = new Date();
        document.getElementById('end-time').textContent = formatDateTime(taskEndTime);
        updateDuration(); // Final update of duration
        
        // Add a completed class to the time section for visual indication
        const timeSection = document.querySelector('.stats-section:first-child');
        if (timeSection) {
            timeSection.classList.add('task-completed-time');
        }
        
        // Show the refresh button and input button
        refreshButton.style.display = 'block';
        showInputButton.style.display = 'block';
        
        // Stop checking for progress
        clearInterval(progressInterval);
        
        // Stop updating the duration
        clearInterval(durationUpdateInterval);
        
        console.log('Task marked as completed at: ' + formatDateTime(taskEndTime));
    }

    // Function to check progress
    function checkProgress() {
        fetch('/progress')
            .then(response => response.text())
            .then(data => {
                // Update duration
                updateDuration();
                
                // Enhanced display of progress data
                const enhancedData = enhanceProgressDisplay(data);
                
                // Update the progress element with the enhanced data
                progressElement.innerHTML = enhancedData;
                
                // Check if the task is completed
                if (!isTaskCompleted && (
                    data.includes('COMPLETE')
                )) {
                    markTaskAsCompleted();
                }
                
                // If this is the first content, set the task start time and reset event tracking
                if (data.trim() !== '' && !window.taskTimeSet) {
                    taskStartTime = new Date();
                    document.getElementById('start-time').textContent = formatDateTime(taskStartTime);
                    eventTimestamps = {};
                    previousContentLength = 0;
                    window.taskTimeSet = true;
                    updateDuration();
                }
                
                // Auto-scroll removed as requested
            })
            .catch(error => {
                console.error('Error fetching progress:', error);
            });
    }
    
    // Check progress immediately and then every 2 seconds
    checkProgress();
    let progressInterval = setInterval(checkProgress, 2000);
    
    // Update duration every second
    durationUpdateInterval = setInterval(() => {
        if (!isTaskCompleted) {
            updateDuration();
        }
    }, 1000);
    
    // Update token statistics every 5 seconds
    updateTokenStats(); // Initial update
    tokenStatsInterval = setInterval(updateTokenStats, 5000);
    
    // Handle show input button click
    showInputButton.addEventListener('click', function() {
        userInputContainer.style.display = 'block';
        showInputButton.style.display = 'none';
    });
    
    // Handle form submission
    additionalInputForm.addEventListener('submit', function(event) {
        event.preventDefault();
        const additionalInput = document.getElementById('additional-input').value;
        const inputType = document.querySelector('input[name="input_type"]:checked').value;
        
        if (additionalInput.trim() === '') {
            alert('Please enter some input before submitting.');
            return;
        }
        
        // Save current progress state in case we need to restore it
        const currentProgressContent = progressElement.innerHTML;
        
        // Create form data
        const formData = new FormData();
        formData.append('additional_input', additionalInput);
        formData.append('input_type', inputType);
        
        // Show loading state
        const submitButton = additionalInputForm.querySelector('button[type="submit"]');
        const originalButtonText = submitButton.innerHTML;
        submitButton.innerHTML = '<span class="btn-icon"><i class="fas fa-spinner fa-spin"></i></span> Processing...';
        submitButton.disabled = true;
        
        // Add a loading indicator to the progress container
        const loadingMessage = document.createElement('div');
        loadingMessage.className = 'processing-message';
        loadingMessage.innerHTML = '<p><i class="fas fa-sync fa-spin"></i> Processing your input...</p>';
        progressElement.appendChild(loadingMessage);
        
        // Send the data to the server
        fetch('/additional_input', {
            method: 'POST',
            body: formData
        })
        .then(response => {
            if (!response.ok) {
                throw new Error(`Server responded with status: ${response.status}`);
            }
            return response.json();
        })
        .then(data => {
            if (data.success) {
                // Reset the form
                additionalInputForm.reset();
                userInputContainer.style.display = 'none';
                
                // Remove the loading message
                const loadingMsg = document.querySelector('.processing-message');
                if (loadingMsg) loadingMsg.remove();
                
                // If it's a new task, reload the page to start fresh
                if (inputType === 'new') {
                    // Use a more reliable page reload method
                    window.location.href = window.location.pathname;
                } else {
                    // For continuing the task, restart progress checking
                    if (progressInterval) clearInterval(progressInterval);
                    
                    // Reset the task completion status and timers
                    if (isTaskCompleted) {
                        isTaskCompleted = false;
                        
                        // Reset the start time to now
                        taskStartTime = new Date();
                        document.getElementById('start-time').textContent = formatDateTime(taskStartTime);
                        
                        // Clear the end time
                        taskEndTime = null;
                        document.getElementById('end-time').textContent = 'In progress...';
                        
                        // Restart duration updates
                        if (!durationUpdateInterval) {
                            durationUpdateInterval = setInterval(() => {
                                updateDuration();
                            }, 1000);
                        }
                        
                        // Remove completed styling if present
                        const timeDisplay = document.querySelector('.time-display');
                        if (timeDisplay) {
                            timeDisplay.classList.remove('task-completed-time');
                        }
                    }
                    
                    // Wait a moment before checking progress to allow server to process
                    setTimeout(() => {
                        checkProgress();
                        progressInterval = setInterval(checkProgress, 2000);
                        
                        // Hide the refresh button as we're continuing
                        if (refreshButton) refreshButton.style.display = 'none';
                        // Show the input button again
                        if (showInputButton) showInputButton.style.display = 'block';
                    }, 1000);
                }
            } else {
                // Remove the loading message
                const loadingMsg = document.querySelector('.processing-message');
                if (loadingMsg) loadingMsg.remove();
                
                // Show error and restore previous progress content
                alert('Error: ' + (data.message || 'Failed to process your input'));
            }
        })
        .catch(error => {
            console.error('Error:', error);
            
            // Remove the loading message
            const loadingMsg = document.querySelector('.processing-message');
            if (loadingMsg) loadingMsg.remove();
            
            // Restore previous progress content
            progressElement.innerHTML = currentProgressContent;
            
            alert('An error occurred while processing your request. Your progress has been restored.');
        })
        .finally(() => {
            // Reset button state
            submitButton.innerHTML = originalButtonText;
            submitButton.disabled = false;
        });
    });
});