USING: accessors io kernel locals math venturi.packaging.timeline ;
IN: venturi.timestamp-controls

:: expect ( condition label -- )
    condition [ label print ] [ label throw ] if ;

:: run-controls ( -- )
    90000 <media-timeline> :> timeline
    timeline 0 discontinuity? not "initial timestamp is not discontinuous" expect
    timeline PTS_MODULUS 100 - >>initial-pts drop
    timeline PTS_MODULUS 100 - >>last-raw-pts drop
    timeline 100 discontinuity? not "forward rollover is not discontinuous" expect
    timeline 200000 discontinuity? "large forward rollover jump is discontinuous" expect
    timeline 100 >>last-raw-pts drop
    timeline PTS_MODULUS 100 - discontinuity? not "reverse rollover is not discontinuous" expect
    timeline PTS_HALF_MODULUS 100 + discontinuity? "half modulus jump is discontinuous" expect
    timeline 500 >>last-raw-pts drop
    timeline 90000 500 + discontinuity? not "exact threshold is not discontinuous" expect
    timeline 90001 500 + discontinuity? "beyond threshold is discontinuous" expect ;

run-controls
