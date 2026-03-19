"""
WebSocket Consumer for real-time log streaming
"""

import json
from channels.generic.websocket import AsyncWebsocketConsumer

class ScraperConsumer(AsyncWebsocketConsumer):
    """Consumer for real-time scraping logs"""
    
    async def connect(self):
        """Handle WebSocket connection"""
        self.task_id = self.scope['url_route']['kwargs']['task_id']
        self.room_group_name = f'scraper_{self.task_id}'
        
        # Join room group
        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )
        
        await self.accept()
        
        # Send connection confirmation
        await self.send(text_data=json.dumps({
            'type': 'connection_established',
            'message': 'Connected to live scraper logs'
        }))
    
    async def disconnect(self, close_code):
        """Handle WebSocket disconnection"""
        # Leave room group
        await self.channel_layer.group_discard(
            self.room_group_name,
            self.channel_name
        )
    
    async def receive(self, text_data):
        """Receive message from WebSocket"""
        pass
    
    async def scraper_message(self, event):
        """Receive message from scraper and send to WebSocket"""
        message = event['message']
        log_type = event.get('log_type', 'info')
        
        # Send message to WebSocket
        await self.send(text_data=json.dumps({
            'type': 'log',
            'message': message,
            'log_type': log_type
        }))

    async def scraper_stats(self, event):
        """Receive stats from scraper and send to WebSocket"""
        # Send stats to WebSocket
        await self.send(text_data=json.dumps({
            'type': 'stats',
            'total_profiles': event.get('total_profiles', 0),
            'emails_extracted': event.get('emails_extracted', 0),
            'completed_profiles': event.get('completed_profiles', 0),
            'progress': event.get('progress', 0)
        }))
