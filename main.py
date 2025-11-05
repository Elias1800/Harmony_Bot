import discord
from discord.ext import commands
from discord import app_commands, ui
import yt_dlp as youtube_dl
import asyncio
from collections import deque

# Permissões
intents = discord.Intents.default()
intents.message_content = True

# Prefixo para chamar comandos
bot = commands.Bot(command_prefix=".", intents=intents)

# Links padrão
ELETRONICA_URL = "https://www.youtube.com/watch?v=bM7SZ5SBzyY"  # Mix eletrônica
RADIO_RS_URL = "https://www.youtube.com/watch?v=your_radio_rs_link"  # Substitua pelo link desejado

# Configurações do yt-dlp
ytdl_format_options = {
    'format': 'bestaudio/best',
    'quiet': True,
    'no_warnings': True,
    'extract_flat': 'in_playlist',
    'ignoreerrors': True
}
ytdl = youtube_dl.YoutubeDL(ytdl_format_options)

# Dicionário para armazenar filas de músicas por servidor
music_queues = {}

class MusicQueue:
    def __init__(self):
        self.queue = deque()
        self.current = None
        self.history = deque(maxlen=10)
        
    def add(self, item):
        self.queue.append(item)
    
    def next(self):
        if self.current:
            self.history.append(self.current)
        if self.queue:
            self.current = self.queue.popleft()
            return self.current
        return None
    
    def previous(self):
        if self.history:
            if self.current:
                self.queue.appendleft(self.current)
            self.current = self.history.pop()
            return self.current
        return None
    
    def clear(self):
        self.queue.clear()
        self.current = None

def get_queue(guild_id):
    if guild_id not in music_queues:
        music_queues[guild_id] = MusicQueue()
    return music_queues[guild_id]

# Função para tocar próxima música
async def play_next(ctx):
    queue = get_queue(ctx.guild.id)
    vc = ctx.voice_client
    
    if not vc:
        return
    
    next_song = queue.next()
    if next_song:
        try:
            data = ytdl.extract_info(next_song['url'], download=False)
            audio_url = data['url']
            
            source = discord.FFmpegPCMAudio(
                audio_url, 
                before_options="-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5"
            )
            player = discord.PCMVolumeTransformer(source, volume=0.5)
            
            def after_playing(error):
                if error:
                    print(f'Erro ao tocar: {error}')
                asyncio.run_coroutine_threadsafe(play_next(ctx), bot.loop)
            
            vc.play(player, after=after_playing)
            
            embed = discord.Embed(
                title="🎵 Tocando Agora",
                description=f"**{next_song['title']}**",
                color=discord.Color.purple()
            )
            embed.set_thumbnail(url=data.get('thumbnail', ''))
            
            view = MusicControlPanel(vc, ctx)
            await ctx.send(embed=embed, view=view)
        except Exception as e:
            await ctx.send(f"❌ Erro ao tocar música: {str(e)}")
            await play_next(ctx)

# Comando para tocar eletrônica
@bot.command()
async def eletronica(ctx):
    """Toca mix de música eletrônica"""
    queue = get_queue(ctx.guild.id)
    queue.clear()
    queue.add({'url': ELETRONICA_URL, 'title': 'Mix Eletrônica'})
    
    vc = ctx.voice_client
    if not vc:
        if ctx.author.voice:
            vc = await ctx.author.voice.channel.connect()
        else:
            return await ctx.send("❌ Você precisa estar em um canal de voz!")
    
    await play_next(ctx)

# Comando para tocar Rádio RS
@bot.command()
async def radiors(ctx):
    """Toca Rádio RS"""
    queue = get_queue(ctx.guild.id)
    queue.clear()
    queue.add({'url': RADIO_RS_URL, 'title': 'Rádio RS'})
    
    vc = ctx.voice_client
    if not vc:
        if ctx.author.voice:
            vc = await ctx.author.voice.channel.connect()
        else:
            return await ctx.send("❌ Você precisa estar em um canal de voz!")
    
    await play_next(ctx)

# Comando para tocar URL
@bot.command()
async def play(ctx, *, url_or_search: str):
    """Toca música do YouTube (URL ou nome)"""
    vc = ctx.voice_client
    
    if not vc:
        if ctx.author.voice:
            vc = await ctx.author.voice.channel.connect()
        else:
            return await ctx.send("❌ Você precisa estar em um canal de voz!")
    
    await ctx.send("🔍 Buscando...")
    
    try:
        # Verifica se é URL ou busca
        if not url_or_search.startswith('http'):
            url_or_search = f"ytsearch1:{url_or_search}"
        
        data = ytdl.extract_info(url_or_search, download=False)
        
        # Verifica se é playlist
        if 'entries' in data:
            playlist_info = data
            for entry in data['entries']:
                if entry:
                    queue = get_queue(ctx.guild.id)
                    queue.add({
                        'url': entry['url'] if 'url' in entry else f"https://www.youtube.com/watch?v={entry['id']}",
                        'title': entry.get('title', 'Sem título')
                    })
            
            await ctx.send(f"📝 Adicionadas {len(data['entries'])} músicas à fila!")
            
            if not vc.is_playing():
                await play_next(ctx)
        else:
            # Música única
            if 'entries' in data:
                data = data['entries'][0]
            
            queue = get_queue(ctx.guild.id)
            queue.add({
                'url': data['webpage_url'],
                'title': data.get('title', 'Sem título')
            })
            
            if not vc.is_playing():
                await play_next(ctx)
            else:
                await ctx.send(f"📝 Adicionado à fila: **{data.get('title')}**")
    
    except Exception as e:
        await ctx.send(f"❌ Erro: {str(e)}")

# Dicionário para armazenar últimas buscas por usuário
last_searches = {}

# Comando para buscar músicas
@bot.command()
async def pesquisa(ctx, *, query: str):
    """Busca músicas no YouTube e mostra 5 resultados"""
    await ctx.send("🔍 Buscando no YouTube...")
    
    try:
        # Configuração específica para busca
        search_opts = {
            'format': 'bestaudio/best',
            'quiet': True,
            'no_warnings': True,
            'default_search': 'ytsearch5',
            'extract_flat': True
        }
        
        with youtube_dl.YoutubeDL(search_opts) as ydl:
            info = ydl.extract_info(f"ytsearch5:{query}", download=False)
        
        if not info or 'entries' not in info or not info['entries']:
            return await ctx.send("❌ Nenhum resultado encontrado!")
        
        # Filtra resultados válidos
        results = [entry for entry in info['entries'] if entry][:5]
        
        if not results:
            return await ctx.send("❌ Nenhum resultado válido encontrado!")
        
        # Armazena resultados para o usuário
        last_searches[ctx.author.id] = results
        
        embed = discord.Embed(
            title="🔍 Resultados da Busca",
            description=f"Busca por: **{query}**\n\nDigite o número da música (1-5) ou clique no botão:",
            color=discord.Color.blue()
        )
        
        for i, entry in enumerate(results, 1):
            title = entry.get('title', 'Sem título')
            duration = entry.get('duration', 0)
            
            # Converte duration para int se for float
            if duration:
                try:
                    duration = int(duration)
                    duration_str = f"{duration//60}:{duration%60:02d}"
                except (ValueError, TypeError):
                    duration_str = "N/A"
            else:
                duration_str = "N/A"
            
            embed.add_field(
                name=f"{i}. {title[:60]}",
                value=f"⏱ {duration_str}",
                inline=False
            )
        
        view = SearchResultsView(ctx, results)
        await ctx.send(embed=embed, view=view)
    
    except Exception as e:
        await ctx.send(f"❌ Erro na busca: {str(e)}")
        print(f"Erro detalhado: {e}")

# Comando para selecionar música por número
@bot.command(name='s')
async def select_song(ctx, number: int):
    """Seleciona uma música da última busca (use: .s 1)"""
    if ctx.author.id not in last_searches:
        return await ctx.send("❌ Faça uma busca primeiro usando `.search <nome da música>`")
    
    results = last_searches[ctx.author.id]
    
    if number < 1 or number > len(results):
        return await ctx.send(f"❌ Número inválido! Escolha entre 1 e {len(results)}")
    
    entry = results[number - 1]
    
    vc = ctx.voice_client
    if not vc:
        if ctx.author.voice:
            vc = await ctx.author.voice.channel.connect()
        else:
            return await ctx.send("❌ Você precisa estar em um canal de voz!")
    
    queue = get_queue(ctx.guild.id)
    video_url = f"https://www.youtube.com/watch?v={entry['id']}"
    queue.add({
        'url': video_url,
        'title': entry.get('title', 'Sem título')
    })
    
    await ctx.send(f"✅ Adicionado: **{entry.get('title')}**")
    
    if not vc.is_playing():
        await play_next(ctx)

# View para resultados de busca
class SearchResultsView(ui.View):
    def __init__(self, ctx, results):
        super().__init__(timeout=60)
        self.ctx = ctx
        self.results = results
        
        for i in range(min(5, len(results))):
            button = ui.Button(label=f"{i+1}", style=discord.ButtonStyle.primary, row=0)
            button.callback = self.make_callback(i)
            self.add_item(button)
    
    def make_callback(self, index):
        async def callback(interaction: discord.Interaction):
            if interaction.user != self.ctx.author:
                return await interaction.response.send_message("❌ Apenas quem solicitou pode selecionar!", ephemeral=True)
            
            entry = self.results[index]
            vc = self.ctx.voice_client
            
            if not vc:
                if self.ctx.author.voice:
                    vc = await self.ctx.author.voice.channel.connect()
                else:
                    return await interaction.response.send_message("❌ Você precisa estar em um canal de voz!", ephemeral=True)
            
            queue = get_queue(self.ctx.guild.id)
            queue.add({
                'url': f"https://www.youtube.com/watch?v={entry['id']}",
                'title': entry.get('title', 'Sem título')
            })
            
            await interaction.response.send_message(f"✅ Adicionado: **{entry.get('title')}**", ephemeral=True)
            
            if not vc.is_playing():
                await play_next(self.ctx)
            
            self.stop()
        
        return callback

# Comando para ver a fila
@bot.command()
async def playlist(ctx):
    """Mostra a fila de músicas"""
    q = get_queue(ctx.guild.id)
    
    if not q.current and not q.queue:
        return await ctx.send("📭 Fila vazia!")
    
    embed = discord.Embed(title="📝 Fila de Músicas", color=discord.Color.green())
    
    if q.current:
        embed.add_field(name="🎵 Tocando agora", value=q.current['title'], inline=False)
    
    if q.queue:
        queue_list = "\n".join([f"{i+1}. {song['title'][:50]}" for i, song in enumerate(list(q.queue)[:10])])
        embed.add_field(name="📋 Próximas", value=queue_list, inline=False)
    
    await ctx.send(embed=embed)

# Comando para pular música
@bot.command()
async def skip(ctx):
    """Pula para a próxima música"""
    vc = ctx.voice_client
    if vc and vc.is_playing():
        vc.stop()
        await ctx.send("⏭ Música pulada!")

# Comando para limpar fila
@bot.command()
async def clear(ctx):
    """Limpa a fila de músicas"""
    queue = get_queue(ctx.guild.id)
    queue.clear()
    await ctx.send("🗑 Fila limpa!")

# Painel de controle
class MusicControlPanel(ui.View):
    def __init__(self, vc, ctx):
        super().__init__(timeout=None)
        self.vc = vc
        self.ctx = ctx
        self.volume = 0.5
        self.is_muted = False
        self.volume_before_mute = 0.5
    
    @ui.button(emoji="⏮", label="", style=discord.ButtonStyle.secondary, row=0)
    async def previous(self, interaction: discord.Interaction, button: ui.Button):
        queue = get_queue(self.ctx.guild.id)
        prev_song = queue.previous()
        
        if prev_song:
            self.vc.stop()
            await play_next(self.ctx)
            await interaction.response.send_message("⏮ Música anterior!", ephemeral=True)
        else:
            await interaction.response.send_message("❌ Não há música anterior!", ephemeral=True)
    
    @ui.button(emoji="🔉", label="", style=discord.ButtonStyle.secondary, row=0)
    async def volume_down(self, interaction: discord.Interaction, button: ui.Button):
        self.volume = max(self.volume - 0.1, 0.0)
        if isinstance(self.vc.source, discord.PCMVolumeTransformer):
            self.vc.source.volume = self.volume
        if self.is_muted:
            self.is_muted = False
        await interaction.response.send_message(f"🔉 Volume: {int(self.volume*100)}%", ephemeral=True)
    
    @ui.button(emoji="⏯", label="", style=discord.ButtonStyle.secondary, row=0)
    async def pause_resume(self, interaction: discord.Interaction, button: ui.Button):
        if self.vc.is_playing():
            self.vc.pause()
            await interaction.response.send_message("⏸ Pausado!", ephemeral=True)
        elif self.vc.is_paused():
            self.vc.resume()
            await interaction.response.send_message("▶ Retomado!", ephemeral=True)
    
    @ui.button(emoji="🔊", label="", style=discord.ButtonStyle.secondary, row=0)
    async def volume_up(self, interaction: discord.Interaction, button: ui.Button):
        self.volume = min(self.volume + 0.1, 1.0)
        if isinstance(self.vc.source, discord.PCMVolumeTransformer):
            self.vc.source.volume = self.volume
        if self.is_muted:
            self.is_muted = False
        await interaction.response.send_message(f"🔊 Volume: {int(self.volume*100)}%", ephemeral=True)
    
    @ui.button(emoji="🔇", label="", style=discord.ButtonStyle.secondary, row=0)
    async def mute_toggle(self, interaction: discord.Interaction, button: ui.Button):
        if not isinstance(self.vc.source, discord.PCMVolumeTransformer):
            return await interaction.response.send_message("❌ Nada está tocando!", ephemeral=True)
        
        if self.is_muted:
            self.volume = self.volume_before_mute
            self.vc.source.volume = self.volume
            self.is_muted = False
            await interaction.response.send_message(f"🔊 Volume restaurado: {int(self.volume*100)}%", ephemeral=True)
        else:
            self.volume_before_mute = self.volume
            self.volume = 0.0
            self.vc.source.volume = 0.0
            self.is_muted = True
            await interaction.response.send_message("🔇 Mutado!", ephemeral=True)
    
    @ui.button(emoji="⏭", label="", style=discord.ButtonStyle.secondary, row=1)
    async def next(self, interaction: discord.Interaction, button: ui.Button):
        self.vc.stop()
        await interaction.response.send_message("⏭ Próxima música!", ephemeral=True)
    
    @ui.button(emoji="⏹", label="", style=discord.ButtonStyle.danger, row=1)
    async def stop(self, interaction: discord.Interaction, button: ui.Button):
        queue = get_queue(self.ctx.guild.id)
        queue.clear()
        if self.vc.is_playing() or self.vc.is_paused():
            self.vc.stop()
        await self.vc.disconnect()
        await interaction.response.send_message("👋 Desconectado!", ephemeral=True)

# Evento de conexão
@bot.event
async def on_ready():
    print(f'✅ Bot conectado como {bot.user}')
    print('\n=== Comandos disponíveis ===')
    print('  .play <url/nome> - Tocar música')
    print('  .pesquisa <nome> - Buscar músicas')
    print('  .s <número> - Selecionar música da busca (ex: .s 1)')
    print('  .lofi - Tocar lo-fi')
    print('  .eletronica - Tocar eletrônica')
    print('  .radiors - Tocar Rádio RS')
    print('  .queue - Ver fila')
    print('  .skip - Pular música')
    print('  .clear - Limpar fila\n')

#TOKEN BOT DO DISCORD
bot.run("----")