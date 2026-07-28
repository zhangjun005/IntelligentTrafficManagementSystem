import { useVideoStore, StreamStatus } from '@/stores/videoStore'

class PlayerPool {
  constructor(maxPlayers = 4) {
    this.maxPlayers = maxPlayers
    this.pool = []
    this.activeStreams = new Map()
    this.cleanupTimer = null
  }

  initialize() {
    for (let i = 0; i < this.maxPlayers; i++) {
      this.pool.push({
        id: `pool_player_${i}`,
        inUse: false,
        streamId: null,
        createdAt: Date.now(),
        lastAccess: Date.now()
      })
    }
    this.startCleanupTimer()
  }

  acquire(streamId) {
    const videoStore = useVideoStore()

    if (this.activeStreams.has(streamId)) {
      const player = this.activeStreams.get(streamId)
      player.lastAccess = Date.now()
      return player
    }

    const idlePlayer = this.pool.find(p => !p.inUse)
    if (idlePlayer) {
      idlePlayer.inUse = true
      idlePlayer.streamId = streamId
      idlePlayer.lastAccess = Date.now()
      this.activeStreams.set(streamId, idlePlayer)
      return idlePlayer
    }

    const oldestActive = this.findOldestActive()
    if (oldestActive) {
      this.release(oldestActive.streamId)
      return this.acquire(streamId)
    }

    return null
  }

  release(streamId) {
    if (!this.activeStreams.has(streamId)) return

    const player = this.activeStreams.get(streamId)
    const videoStore = useVideoStore()

    player.inUse = false
    player.streamId = null
    player.lastAccess = Date.now()
    this.activeStreams.delete(streamId)
  }

  findOldestActive() {
    let oldest = null
    let oldestTime = Infinity

    for (const [streamId, player] of this.activeStreams) {
      if (player.lastAccess < oldestTime) {
        oldestTime = player.lastAccess
        oldest = player
      }
    }
    return oldest
  }

  startCleanupTimer() {
    if (this.cleanupTimer) return

    this.cleanupTimer = setInterval(() => {
      const now = Date.now()
      const idleTimeout = 60000

      for (const [streamId, player] of this.activeStreams) {
        if (now - player.lastAccess > idleTimeout) {
          console.log(`[PlayerPool] 释放空闲播放器: ${streamId}`)
          this.release(streamId)
        }
      }
    }, 30000)
  }

  stopCleanupTimer() {
    if (this.cleanupTimer) {
      clearInterval(this.cleanupTimer)
      this.cleanupTimer = null
    }
  }

  getStatus() {
    return {
      total: this.maxPlayers,
      available: this.pool.filter(p => !p.inUse).length,
      inUse: this.pool.filter(p => p.inUse).length,
      activeStreams: Array.from(this.activeStreams.keys())
    }
  }

  destroy() {
    this.stopCleanupTimer()
    this.activeStreams.clear()
    this.pool = []
  }
}

const playerPool = new PlayerPool(4)
playerPool.initialize()

export default playerPool

export { PlayerPool }
