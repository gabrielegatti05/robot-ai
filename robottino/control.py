"""Motor commands, expiring backend ownership and stale-command rejection."""


class RobotControl:
    def __init__(self, robot, clock, diff, new_epoch, motion_enabled=False, forward_rpm=10):
        self.robot = robot
        self.clock = clock
        self.diff = diff
        self.new_epoch = new_epoch
        self.motion_enabled = motion_enabled
        self.forward_rpm = forward_rpm
        self.session = None
        self.epoch = None
        self.last_heartbeat = 0
        self.last_seq = -1
        self.message = 'Alvik avviato, motori comandati a zero'
        self.robot.set_wheels_speed(0, 0)

    def stop(self, message):
        self.robot.set_wheels_speed(0, 0)
        self.message = message

    def expire(self, wifi_ok=True):
        if self.session is not None and (not wifi_ok or
                self.diff(self.clock(), self.last_heartbeat) >= 3000):
            self.stop('Arresto: Wi-Fi o heartbeat del backend assente')
            self.session = None
            self.epoch = None
            self.last_seq = -1

    def heartbeat(self, session):
        self.expire()
        if not isinstance(session, str) or not 1 <= len(session) <= 64:
            return 400, {'ok': False, 'message': 'Sessione non valida'}
        if self.session is not None and session != self.session:
            return 409, {'ok': False, 'message': 'Un altro backend controlla Alvik'}
        if self.session is None:
            self.session = session
            self.epoch = self.new_epoch()
            self.last_seq = -1
        self.last_heartbeat = self.clock()
        return 200, {'ok': True, 'epoch': self.epoch}

    def command(self, action, data):
        self.expire()
        seq = data.get('seq')
        valid = (self.epoch is not None and data.get('epoch') == self.epoch and
                 type(seq) is int and seq > self.last_seq)
        if action == 'stop':
            # Rotating the epoch also rejects delayed forwards after an unowned STOP.
            self.stop('STOP ricevuto: motori comandati a zero')
            if self.session is not None:
                self.epoch = self.new_epoch()
                self.last_seq = -1
            return 200, {'ok': True, 'message': 'STOP ricevuto da Alvik'}
        if not valid:
            return 409, {'ok': False, 'message': 'Comando scaduto o fuori sequenza'}
        self.last_seq = seq
        if not self.motion_enabled:
            return 409, {'ok': False, 'message': 'Movimento disabilitato nella configurazione del robot'}
        self.robot.set_wheels_speed(self.forward_rpm, self.forward_rpm)
        self.message = 'Avanti ricevuto: velocità ruote impostata'
        return 200, {'ok': True, 'message': 'Avanti ricevuto da Alvik'}

    def status(self):
        self.expire()
        left, right = self.robot.get_wheels_speed()
        values = (left, right)
        if any(not isinstance(v, (int, float)) or v != v or abs(v) == float('inf') for v in values):
            state = 'unknown'
        else:
            state = 'moving' if max(abs(left), abs(right)) > 0.5 else 'stopped'
        return {'state': state, 'message': self.message,
                'epoch': self.epoch, 'motion_enabled': self.motion_enabled}
